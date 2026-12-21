"""Marts: metrics recomputed independently in Python, and batch-incremental = full rebuild."""

import csv
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
from dbt.cli.main import dbtRunner

from ecommerce_elt import batching, loader, pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import generate

DBT_DIR = str(PROJECT_ROOT / "dbt")
TS = "%Y-%m-%d %H:%M:%S"
FACT_COLS = {
    "fct_orders": "* exclude (_load_id, _source_loaded_at)",
    "fct_order_items": "* exclude (_load_id, _source_loaded_at)",
    "fct_payments": "* exclude (_load_id, _source_loaded_at)",
}


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _dbt(db: Path, tmp: Path, *extra: str) -> None:
    res = dbtRunner().invoke([
        "build", "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR,
        "--target-path", str(tmp / "target"), "--log-path", str(tmp / "logs"), *extra,
    ])  # fmt: skip
    assert res.success, res.exception


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    return load_settings()


def _facts(db: Path) -> dict[str, list]:
    with duckdb.connect(str(db)) as con:
        return {
            t: sorted(con.execute(f"select {cols} from marts.{t}").fetchall(), key=str)
            for t, cols in FACT_COLS.items()
        }


# ---- metrics recomputed in Python ----------------------------------------------------------


def _expected_metrics(src: Path) -> dict[tuple, dict]:
    orders = _rows(src / "olist_orders_dataset.csv")
    customers = {c["customer_id"]: c for c in _rows(src / "olist_customers_dataset.csv")}
    value = defaultdict(Decimal)
    for i in _rows(src / "olist_order_items_dataset.csv"):
        value[i["order_id"]] += Decimal(i["price"]) + Decimal(i["freight_value"])
    scores = defaultdict(list)
    for r in _rows(src / "olist_order_reviews_dataset.csv"):
        scores[r["order_id"]].append(int(r["review_score"]))
    latest = {}  # person -> (purchased, state)
    for o in orders:
        c = customers[o["customer_id"]]
        ts = datetime.strptime(o["order_purchase_timestamp"], TS)
        if c["customer_unique_id"] not in latest or ts > latest[c["customer_unique_id"]][0]:
            latest[c["customer_unique_id"]] = (ts, c["customer_state"])
    groups = defaultdict(lambda: defaultdict(list))
    for o in orders:
        if o["order_status"] in ("canceled", "unavailable"):
            continue
        purchased = datetime.strptime(o["order_purchase_timestamp"], TS)
        state = latest[customers[o["customer_id"]]["customer_unique_id"]][1]
        g = groups[(date(purchased.year, purchased.month, 1), state)]
        g["value"].append(value[o["order_id"]])
        if o["order_delivered_customer_date"]:
            delivered = datetime.strptime(o["order_delivered_customer_date"], TS)
            estimated = datetime.strptime(o["order_estimated_delivery_date"], TS).date()
            g["days"].append((delivered.date() - purchased.date()).days)
            g["on_time"].append(1 if delivered.date() <= estimated else 0)
        if scores[o["order_id"]]:
            g["score"].append(sum(scores[o["order_id"]]) / len(scores[o["order_id"]]))
    out = {}
    for key, g in groups.items():
        out[key] = {
            "orders": len(g["value"]),
            "revenue": sum(g["value"]),
            "delivered": len(g["days"]),
            "on_time_rate": round(sum(g["on_time"]) / len(g["on_time"]), 4) if g["days"] else None,
            "avg_delivery_days": round(sum(g["days"]) / len(g["days"]), 2) if g["days"] else None,
            "avg_review_score": round(sum(g["score"]) / len(g["score"]), 2) if g["score"] else None,
        }
    return out


def test_metrics_match_independent_python_calculation(env, tmp_path):
    generate(env.source_dir, n_orders=150, seed=44, defects_per_type=0)
    statuses = {o["order_status"] for o in _rows(env.source_dir / "olist_orders_dataset.csv")}
    assert {"canceled", "unavailable", "shipped"} <= statuses  # the sample exercises exclusions
    pipeline.main(["ingest"])
    _dbt(env.duckdb_path, tmp_path)
    with duckdb.connect(str(env.duckdb_path)) as con:
        rows = con.execute(
            "select purchase_month, customer_state, orders, revenue, delivered_orders, "
            "on_time_rate, "
            "avg_delivery_days, avg_review_score from marts.metrics_monthly"
        ).fetchall()
    got = {
        (m, s): {"orders": o, "revenue": r, "delivered": d,
                 "on_time_rate": None if t is None else round(float(t), 4),
                 "avg_delivery_days": None if a is None else round(float(a), 2),
                 "avg_review_score": None if v is None else round(float(v), 2)}
        for m, s, o, r, d, t, a, v in rows
    }  # fmt: skip
    assert got == _expected_metrics(env.source_dir)


# ---- incremental ---------------------------------------------------------------------------


def test_loading_batches_gradually_equals_full_build(env, tmp_path):
    generate(env.source_dir, n_orders=60, seed=45, defects_per_type=1)
    pipeline.main(["split"])
    batches = batching.list_batches(env.landing_dir)
    third = len(batches) // 3
    with duckdb.connect(str(env.duckdb_path)) as con:
        loader.ensure_schema(con)
    for chunk in (batches[:third], batches[third : 2 * third], batches[2 * third :]):
        with duckdb.connect(str(env.duckdb_path)) as con:
            for b in chunk:
                loader.load_batch(con, env.landing_dir, b)
        _dbt(env.duckdb_path, tmp_path)  # incremental after the first run
    incremental = _facts(env.duckdb_path)
    _dbt(env.duckdb_path, tmp_path, "--full-refresh")
    assert incremental == _facts(env.duckdb_path)
    assert all(incremental.values())


def test_reloaded_batch_replaces_its_rows(env, tmp_path):
    generate(env.source_dir, n_orders=60, seed=46, defects_per_type=0)
    pipeline.main(["ingest"])
    _dbt(env.duckdb_path, tmp_path)
    # change one order in its landing file so that it is now quarantined
    with duckdb.connect(str(env.duckdb_path)) as con:
        order_id, batch = con.execute(
            "select order_id, _batch_id from marts.fct_orders order by order_id limit 1"
        ).fetchone()
    path = env.landing_dir / batch / "orders.csv"
    rows = _rows(path)
    for r in rows:
        if r["order_id"] == order_id:
            r["order_status"] = "lost"
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    pipeline.main(["load", "--batch", batch])
    _dbt(env.duckdb_path, tmp_path)  # incremental
    with duckdb.connect(str(env.duckdb_path)) as con:
        assert con.execute(
            "select count(*) from marts.fct_orders where order_id = ?", [order_id]
        ).fetchone() == (0,)
        assert con.execute(
            "select count(*) from marts.fct_order_items where order_id = ?", [order_id]
        ).fetchone() == (0,)
    incremental = _facts(env.duckdb_path)
    _dbt(env.duckdb_path, tmp_path, "--full-refresh")
    assert incremental == _facts(env.duckdb_path)


def test_reference_reload_is_reported_for_full_refresh(env):
    generate(env.source_dir, n_orders=20, seed=47, defects_per_type=0)
    pipeline.cmd_split(env)
    assert pipeline.cmd_load(env, None, False) is True  # first load includes reference
    assert pipeline.cmd_load(env, None, False) is False  # nothing changed
    dated = [b for b in batching.list_batches(env.landing_dir) if batching.is_dated(b)][0]
    orders = env.landing_dir / dated / "orders.csv"
    orders.write_text(orders.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert pipeline.cmd_load(env, None, False) is False  # a dated batch changed: incremental
    sellers = env.landing_dir / "reference" / "sellers.csv"
    sellers.write_text(sellers.read_text(encoding="utf-8") + "s-new,01001,x,SP\n", "utf-8")
    assert pipeline.cmd_load(env, None, False) is True
