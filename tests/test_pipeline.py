"""End-to-end ingest on synthetic data: source rows = raw rows + rejected, idempotent."""

import csv

import duckdb
import pytest

from ecommerce_elt import batching, loader, pipeline
from ecommerce_elt.settings import load_settings
from ecommerce_elt.sources.olist import TABLES
from ecommerce_elt.synthetic import generate


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    s = load_settings()
    generate(s.source_dir, n_orders=60, seed=9, defects_per_type=2)  # small: fast tests
    return s


def _source_counts(s):
    out = {}
    for t in TABLES:
        with (s.source_dir / t.filename).open(encoding="utf-8", newline="") as fh:
            out[t.name] = sum(1 for _ in csv.DictReader(fh))
    return out


def test_ingest_loads_every_source_row(settings):
    pipeline.main(["ingest"])
    with duckdb.connect(str(settings.duckdb_path)) as con:
        for table, n in _source_counts(settings).items():
            raw = con.execute(f"select count(*) from raw.{table}").fetchone()[0]
            rej = con.execute(
                "select count(*) from raw._rejected where table_name = ?", [table]
            ).fetchone()[0]
            assert raw + rej == n, table


def test_second_ingest_changes_nothing(settings):
    pipeline.main(["ingest"])
    with duckdb.connect(str(settings.duckdb_path)) as con:
        before = con.execute("select count(*) from raw.order_items").fetchone()[0]
    pipeline.main(["ingest"])
    with duckdb.connect(str(settings.duckdb_path)) as con:
        assert con.execute("select count(*) from raw.order_items").fetchone()[0] == before
        latest = con.execute(
            "select status from audit.load_log qualify row_number() over "
            "(partition by table_name, batch_id order by loaded_at desc) = 1"
        ).fetchall()
        statuses = {s for (s,) in latest}
    assert statuses == {"unchanged"}


def test_batch_order_does_not_change_the_result(settings, tmp_path):
    """Loading batches newest-first gives the same raw rows as oldest-first."""
    pipeline.main(["split"])
    batches = batching.list_batches(settings.landing_dir)
    results = []
    for order in (batches, list(reversed(batches))):
        con = duckdb.connect()
        loader.ensure_schema(con)
        for b in order:
            loader.load_batch(con, settings.landing_dir, b)
        cols = ", ".join(f'"{c}"' for c in TABLES[1].columns)
        results.append(sorted(con.execute(f"select {cols}, _batch_id from raw.order_items")
                              .fetchall(), key=str))  # fmt: skip
        con.close()
    assert results[0] == results[1]


def test_olist_without_files_gives_clear_message(settings, monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "olist")
    with pytest.raises(SystemExit, match="make data-olist"):
        pipeline.main(["split"])


def test_invalid_data_source(monkeypatch):
    monkeypatch.setenv("DATA_SOURCE", "kaggle")
    with pytest.raises(ValueError, match="DATA_SOURCE"):
        load_settings()
