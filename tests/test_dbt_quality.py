"""Quarantine rules on synthetic data, scored against the ground truth.

Expected counts are computed here from the generated CSVs and ground_truth.csv, independently
of the SQL, including the cascade: an order with a quarantined item is quarantined, and every
item, payment and review of a quarantined order follows it.
"""

import csv
from collections import Counter
from pathlib import Path

import duckdb
import pytest
from dbt.cli.main import dbtRunner

from ecommerce_elt import pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import GROUND_TRUTH_FILE, generate

DBT_DIR = str(PROJECT_ROOT / "dbt")
N = 2  # defects per type

# ground-truth defect -> rule that must catch it (None: format variation fixed in staging)
DEFECT_RULE = {
    "invalid_status": "ORD_STATUS_INVALID",
    "orphan_customer": "ORD_CUSTOMER_ORPHAN",
    "delivered_before_purchase": "ORD_DELIVERED_BEFORE_PURCHASE",
    "delivered_without_date": "ORD_DELIVERED_WITHOUT_DATE",
    "payment_mismatch": "ORD_PAYMENT_MISMATCH",
    "negative_price": "ITEM_PRICE_NEGATIVE",
    "orphan_order_item": "ITEM_ORDER_ORPHAN",
    "review_score_out_of_range": "REV_SCORE_OUT_OF_RANGE",
    "duplicate_review": "REV_KEY_DUPLICATE",
    "invalid_state": "CUS_STATE_INVALID",
    "category_without_translation": "PRD_CATEGORY_UNTRANSLATED",
    "non_iso_timestamp": None,
    "malformed_decimal": None,
}


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _build(tmp_path, monkeypatch, defects: int, edit=None):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    s = load_settings()
    generate(s.source_dir, n_orders=150, seed=33, defects_per_type=defects)
    if edit:
        edit(s.source_dir)
    pipeline.main(["ingest"])
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(s.duckdb_path))
    res = dbtRunner().invoke([
        "build", "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR,
        "--target-path", str(tmp_path / "target"), "--log-path", str(tmp_path / "logs"),
    ])  # fmt: skip
    assert res.success, res.exception  # includes staging = clean + quarantine, per entity
    return s


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("quality")
    s = _build(tmp, mp, N)
    con = duckdb.connect(str(s.duckdb_path))
    yield s, con
    con.close()
    mp.undo()


def _hits(con) -> dict[str, int]:
    rows = con.execute("select rule_id, rows_hit from quarantine.quality_rule_results").fetchall()
    return {r: n for r, n in rows if n}


def _expected(source: Path) -> Counter:
    truth = _rows(source / GROUND_TRUTH_FILE)
    expected = Counter()
    blocked_orders = set()
    for t in truth:
        rule = DEFECT_RULE[t["defect"]]
        if rule:
            expected[rule] += 1
        key = t["row_key"].split("|")[0]
        if t["defect"] in ("invalid_status", "orphan_customer", "delivered_before_purchase"):
            blocked_orders.add(key)
        if t["defect"] == "negative_price":
            blocked_orders.add(key)
            expected["ORD_ITEM_QUARANTINED"] += 1
    for name, rule in [("olist_order_items_dataset.csv", "ITEM_ORDER_QUARANTINED"),
                       ("olist_order_payments_dataset.csv", "PAY_ORDER_QUARANTINED"),
                       ("olist_order_reviews_dataset.csv", "REV_ORDER_QUARANTINED")]:  # fmt: skip
        n = sum(1 for r in _rows(source / name) if r["order_id"] in blocked_orders)
        if n:
            expected[rule] += n
    return expected


def test_rule_hits_match_ground_truth_including_cascade(built):
    s, con = built
    assert _hits(con) == dict(_expected(s.source_dir))


def test_format_variations_are_not_quarantined(built):
    s, con = built
    truth = _rows(s.source_dir / GROUND_TRUTH_FILE)
    for defect, table, key_sql in [
        ("non_iso_timestamp", "int_orders", "order_id"),
        ("malformed_decimal", "int_order_items", "order_id || '|' || order_item_id"),
    ]:
        keys = [t["row_key"] for t in truth if t["defect"] == defect]
        found = con.execute(
            f"select count(*) from intermediate.{table} where {key_sql} in ?", [keys]
        ).fetchone()[0]
        assert found == len(keys) == N, defect


def test_quarantine_rows_explain_themselves(built):
    _, con = built
    rows = con.execute(
        "select rule_ids, reasons from quarantine.quarantine_orders"
        " union all select rule_ids, reasons from quarantine.quarantine_order_items"
    ).fetchall()
    assert rows
    for ids, reasons in rows:
        assert len(ids) == len(reasons) > 0
        assert all(reason.startswith(f"{i}: ") for i, reason in zip(ids, reasons, strict=True))


def test_every_rule_in_catalog_and_results(built):
    _, con = built
    catalog = con.execute("select count(*) from quarantine.quality_rules").fetchone()[0]
    results = con.execute("select count(*) from quarantine.quality_rule_results").fetchone()[0]
    assert catalog == results >= 40


def test_clean_data_hits_no_rule(tmp_path, monkeypatch):
    s = _build(tmp_path, monkeypatch, defects=0)
    with duckdb.connect(str(s.duckdb_path)) as con:
        assert _hits(con) == {}


def test_row_with_two_violations_is_one_quarantine_row_with_two_reasons(tmp_path, monkeypatch):
    def edit(d: Path):
        path = d / "olist_orders_dataset.csv"
        rows = _rows(path)
        rows[0]["order_status"] = "lost"
        rows[0]["customer_id"] = "nobody"
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    s = _build(tmp_path, monkeypatch, defects=0, edit=edit)
    with duckdb.connect(str(s.duckdb_path)) as con:
        q = con.execute("select rule_ids from quarantine.quarantine_orders").fetchall()
    assert len(q) == 1
    assert sorted(q[0][0]) == ["ORD_CUSTOMER_ORPHAN", "ORD_STATUS_INVALID"]


def test_zero_price_is_a_warning_not_a_block(tmp_path, monkeypatch):
    def edit(d: Path):
        path = d / "olist_order_items_dataset.csv"
        rows = _rows(path)
        rows[0]["price"] = "0.00"
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    s = _build(tmp_path, monkeypatch, defects=0, edit=edit)
    with duckdb.connect(str(s.duckdb_path)) as con:
        hits = _hits(con)
    # the payment no longer matches either, since the synthetic payment was for the old price
    assert hits == {"ITEM_PRICE_ZERO": 1, "ORD_PAYMENT_MISMATCH": 1}
