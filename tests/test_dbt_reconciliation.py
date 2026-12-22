"""Reconciliation (decision 006): rows read = rejected + quarantined + published per entity and
batch, money included, and the build fails as soon as one row or one cent goes missing."""

import csv
from pathlib import Path

import duckdb
import pytest
from dbt.cli.main import dbtRunner

from ecommerce_elt import pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.sources.olist import TABLES
from ecommerce_elt.synthetic import generate

DBT_DIR = str(PROJECT_ROOT / "dbt")


def _dbt(tmp: Path, command: str, *extra: str):
    return dbtRunner().invoke([
        command, "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR,
        "--target-path", str(tmp / "target"), "--log-path", str(tmp / "logs"), *extra,
    ])  # fmt: skip


def _csv_rows(path: Path) -> int:
    with path.open(encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.DictReader(fh))


@pytest.fixture
def built(tmp_path, monkeypatch):
    """Synthetic data with injected defects, one unreadable line added to a landing file."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    s = load_settings()
    generate(s.source_dir, n_orders=80, seed=61, defects_per_type=1)
    pipeline.main(["split"])
    broken = sorted(s.landing_dir.glob("*/order_items.csv"))[0]
    with broken.open("a", encoding="utf-8") as fh:
        fh.write("only,three,fields\n")
    pipeline.main(["load"])
    assert _dbt(tmp_path, "build").success
    return s, broken.parent.name


def _recon(db: Path) -> dict[str, dict]:
    with duckdb.connect(str(db)) as con:
        rows = con.execute(
            "select entity, sum(rows_read), sum(rows_rejected), sum(rows_quarantined), "
            "sum(rows_published), count(*) filter (where status != 'ok') "
            "from audit.reconciliation group by entity"
        ).fetchall()
    return {e: {"read": r, "rejected": j, "quarantined": q, "published": p, "bad": b}
            for e, r, j, q, p, b in rows}  # fmt: skip


def test_every_entity_closes_and_matches_the_source_files(built):
    s, _ = built
    got = _recon(s.duckdb_path)
    assert set(got) == {t.name for t in TABLES}
    for t in TABLES:  # read counts come from the original CSVs, not from the loader
        expected = _csv_rows(s.source_dir / t.filename) + (t.name == "order_items")
        assert got[t.name]["read"] == expected, t.name
        assert got[t.name]["bad"] == 0
    assert got["order_items"]["rejected"] == 1
    assert sum(g["quarantined"] for g in got.values()) > 0  # defects exercised the account
    with duckdb.connect(str(s.duckdb_path)) as con:
        published = con.execute("select count(*) from marts.fct_order_items").fetchone()[0]
        money = con.execute(
            "select sum(amount_published) from audit.reconciliation where entity = 'order_items'"
        ).fetchone()[0]
        fact_money = con.execute(
            "select sum(price + freight_value) from marts.fct_order_items"
        ).fetchone()[0]
    assert got["order_items"]["published"] == published
    assert money == fact_money


def test_rejected_line_is_counted_in_its_batch(built):
    s, batch = built
    with duckdb.connect(str(s.duckdb_path)) as con:
        row = con.execute(
            "select rows_rejected, status from audit.reconciliation "
            "where entity = 'order_items' and batch_id = ?",
            [batch],
        ).fetchone()
    assert row == (1, "ok")


@pytest.mark.parametrize(
    ("sql", "difference"),
    [
        # one published row lost
        ("delete from marts.fct_order_items where rowid = 0", "row_difference"),
        # one quarantined row lost (the quarantine is a table, so the row really disappears)
        ("delete from quarantine.quarantine_orders where rowid = 0", "row_difference"),
        # one cent lost on the way to the fact table
        ("update marts.fct_order_items set price = price - 0.01 where rowid = 0",
         "amount_difference"),
        # the raw layer lost a row the loader said it wrote
        ("delete from raw.orders where rowid = 0", "load_difference"),
    ],
)  # fmt: skip
def test_a_missing_row_or_cent_fails_the_build(built, tmp_path, sql, difference):
    s, _ = built
    with duckdb.connect(str(s.duckdb_path)) as con:
        con.execute(sql)
    # rebuild only the reconciliation, so the tampered tables are not rebuilt over
    res = _dbt(tmp_path, "build", "--select", "reconciliation")
    assert not res.success
    failed = {r.node.name for r in res.result if r.status == "fail"}
    assert "assert_reconciliation_closes" in failed
    with duckdb.connect(str(s.duckdb_path)) as con:
        bad = con.execute(
            f"select count(*) from audit.reconciliation where {difference} != 0"
        ).fetchone()[0]
    assert bad == 1
