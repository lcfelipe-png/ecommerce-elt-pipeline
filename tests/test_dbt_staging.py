"""dbt staging on synthetic data: each injected structural defect raises exactly its warning."""

import csv
from pathlib import Path

import pytest
from dbt.cli.main import dbtRunner

from ecommerce_elt import pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import generate

DBT_DIR = str(PROJECT_ROOT / "dbt")

# test name -> (status, failures) expected with defects_per_type=2.
# accepted_values counts distinct bad values; unique counts duplicated keys; relationships rows.
EXPECTED_WARNINGS = {
    "unique_stg_order_reviews_review_id_order_id": 2,  # duplicate_review
    "relationships_stg_order_items_order_id__order_id__ref_stg_orders_": 2,  # orphan_order_item
    "relationships_stg_orders_customer_id__customer_id__ref_stg_customers_": 2,  # orphan_customer
    "relationships_stg_products_product_category_name__product_category_name__ref_"
    "stg_product_category_name_translation_": 2,  # category_without_translation
    "accepted_values_stg_orders_order_status": 1,  # invalid_status ('unknown_status')
    "accepted_values_stg_customers_customer_state": 1,  # invalid_state ('XX')
}


def _build(
    tmp_path: Path, monkeypatch, defects: int, edit=None, expect_success: bool = True
) -> dict[str, tuple[str, int]]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    s = load_settings()
    generate(s.source_dir, n_orders=120, seed=21, defects_per_type=defects)
    if edit:
        edit(s.source_dir)
    pipeline.main(["ingest"])
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(s.duckdb_path))
    res = dbtRunner().invoke([
        "build", "--select", "staging", "--indirect-selection", "cautious",
        "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR,
        "--target-path", str(tmp_path / "target"), "--log-path", str(tmp_path / "logs"),
    ])  # fmt: skip
    assert res.success is expect_success, res.exception
    out = {}
    for r in res.result.results:
        name = r.node.name
        for prefix in EXPECTED_WARNINGS:
            if name.startswith(prefix):
                name = prefix  # accepted_values names include every value
        out[name] = (str(r.status), r.failures or 0)
    return out


def test_defects_raise_exactly_the_expected_warnings(tmp_path, monkeypatch):
    results = _build(tmp_path, monkeypatch, defects=2)
    warned = {n: f for n, (status, f) in results.items() if status == "warn"}
    assert warned == EXPECTED_WARNINGS
    assert all(status in ("pass", "success") for n, (status, _) in results.items()
               if n not in warned)  # fmt: skip


def test_clean_data_passes_every_test(tmp_path, monkeypatch):
    results = _build(tmp_path, monkeypatch, defects=0)
    assert {s for s, _ in results.values()} <= {"pass", "success"}, results


def _set_first(source_dir: Path, filename: str, column: str, value: str) -> None:
    path = source_dir / filename
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    rows[0][column] = value
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_unparseable_values_are_flagged_not_dropped(tmp_path, monkeypatch):
    def edit(d):
        _set_first(d, "olist_order_items_dataset.csv", "price", "abc")
        _set_first(d, "olist_orders_dataset.csv", "order_purchase_timestamp", "31/02/2018 10:00:00")

    results = _build(tmp_path, monkeypatch, defects=0, edit=edit)
    assert results["empty_list_stg_order_items__parse_errors"] == ("warn", 1)
    assert results["empty_list_stg_orders__parse_errors"] == ("warn", 1)


def test_null_key_stops_the_build(tmp_path, monkeypatch):
    """Null keys are structural errors (severity error), unlike content problems."""

    def edit(d):
        _set_first(d, "olist_order_items_dataset.csv", "order_id", "")

    results = _build(tmp_path, monkeypatch, defects=0, edit=edit, expect_success=False)
    assert results["not_null_stg_order_items_order_id"] == ("fail", 1)


@pytest.fixture(scope="module")
def show():
    """Evaluate SQL expressions that use the project macros, through `dbt show --inline`."""

    def run(expr: str):
        res = dbtRunner().invoke([
            "show", "--inline", f"select {expr} as v", "--project-dir", DBT_DIR,
            "--profiles-dir", DBT_DIR, "--output", "json", "--quiet",
        ])  # fmt: skip
        assert res.success, res.exception
        return res.result.results[0].agate_table.rows[0][0]

    return run


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "show.duckdb"))


@pytest.mark.parametrize(
    "raw, expected",
    [("12.50", "12.50"), ("12,50", "12.50"), ("1.234,56", "1234.56"), ("-0,01", "-0.01"),
     (" 7 ", "7.00"), ("abc", None), ("12.5.0", None), ("", None), ("1,234.56", None)],
)  # fmt: skip
def test_parse_decimal(show, raw, expected):
    value = show(f"cast({{{{ parse_decimal(\"'{raw}'\") }}}} as varchar)")
    assert value == expected


@pytest.mark.parametrize(
    "raw, expected",
    [("2018-01-02 03:04:05", "2018-01-02 03:04:05"), ("02/01/2018 03:04:05", "2018-01-02 03:04:05"),
     ("2018-01-02", "2018-01-02 00:00:00"), ("31/02/2018", None), ("2018/01/02", None)],
)  # fmt: skip
def test_parse_timestamp(show, raw, expected):
    assert show(f"cast({{{{ parse_timestamp(\"'{raw}'\") }}}} as varchar)") == expected


@pytest.mark.parametrize(
    "macro, raw, expected",
    [("clean_city", " São Paulo ", "sao paulo"), ("clean_state", " sp", "SP"),
     ("clean_zip_prefix", "1001", "01001"), ("clean_zip_prefix", "123456", None),
     ("clean_text", "   ", None)],
)  # fmt: skip
def test_cleaning_macros(show, macro, raw, expected):
    assert show(f"{{{{ {macro}(\"'{raw}'\") }}}}") == expected
