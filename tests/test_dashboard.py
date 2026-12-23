"""Dashboard: every number = an independent query on the marts (or the dbt metrics), both pages
render without errors, and the app never keeps the warehouse locked."""

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from ecommerce_elt.dashboard import queries as q
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import generate

APP = str(PROJECT_ROOT / "src" / "ecommerce_elt" / "dashboard" / "app.py")


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    """Built in a separate process, like in real use: dbt in this process would keep the file
    open read-write, and DuckDB refuses a read-only connection next to it."""
    tmp = tmp_path_factory.mktemp("dash")
    env = {**os.environ, "DATA_DIR": str(tmp), "DUCKDB_PATH": str(tmp / "w.duckdb"),
           "DATA_SOURCE": "synthetic"}  # fmt: skip
    generate(load_settings(env).source_dir, n_orders=300, seed=81, defects_per_type=1)
    subprocess.run([sys.executable, "-m", "ecommerce_elt.pipeline", "run"], env=env,
                   check=True, capture_output=True)  # fmt: skip
    return tmp / "w.duckdb"


@pytest.fixture
def con(warehouse):
    c = q.connect(warehouse)
    yield c
    c.close()


def _all(con) -> q.Filters:
    return q.Filters(*q.month_range(con))


def test_kpis_match_the_dbt_metrics_and_the_fact_table(con):
    k = q.kpis(con, _all(con))
    orders, revenue = con.execute(
        "select sum(orders), sum(revenue) from marts.metrics_monthly"
    ).fetchone()
    assert (k["orders"], k["revenue"]) == (orders, revenue)
    on_time, days = con.execute(
        "select sum(is_on_time::int) / count(*), avg(delivery_days) from marts.fct_orders "
        "where is_valid_sale and is_delivered"
    ).fetchone()
    assert k["on_time_rate"] == round(on_time, 4)
    assert k["avg_delivery_days"] == round(days, 2)
    assert k["avg_ticket"] == round(float(revenue) / orders, 2)


def test_state_and_month_filters(con):
    first, last = q.month_range(con)
    state = q.states(con)[0]
    k = q.kpis(con, q.Filters(first, last, (state,)))
    expected = con.execute(
        "select sum(orders), sum(revenue) from marts.metrics_monthly where customer_state = ?",
        [state],
    ).fetchone()
    assert (k["orders"], k["revenue"]) == expected
    one = q.kpis(con, q.Filters(last, last))
    assert (
        one["orders"]
        == con.execute(
            "select sum(orders) from marts.metrics_monthly where purchase_month = ?", [last]
        ).fetchone()[0]
    )


def test_breakdowns_add_up_to_the_kpis(con):
    f = _all(con)
    k = q.kpis(con, f)
    assert q.by_state(con, f)["revenue"].sum() == pytest.approx(float(k["revenue"]))
    assert q.monthly(con, f)["orders"].sum() == k["orders"]
    with_coords = con.execute(
        "select count(*) from marts.fct_orders as f join marts.dim_customer as c "
        "using (customer_unique_id) where f.is_valid_sale and c.latitude is not null"
    ).fetchone()[0]
    assert 0 < q.regions(con, f)["orders"].sum() == with_coords
    cats = q.categories(con, f, top=1000)
    assert cats["revenue"].sum() == pytest.approx(float(con.execute(
        "select sum(revenue) from marts.metrics_category_monthly"
    ).fetchone()[0]))  # fmt: skip


def test_regions_leave_out_customers_without_coordinates(warehouse, tmp_path):
    copy = tmp_path / "copy.duckdb"
    copy.write_bytes(warehouse.read_bytes())
    with duckdb.connect(str(copy)) as c:
        c.execute("update marts.dim_customer set latitude = null, longitude = null "
                  "where rowid % 3 = 0")  # fmt: skip
    with q.connect(copy) as c:
        f = _all(c)
        regions = q.regions(c, f)
        expected = c.execute(
            "select count(*) from marts.fct_orders as f join marts.dim_customer as c "
            "using (customer_unique_id) where f.is_valid_sale and c.latitude is not null"
        ).fetchone()[0]
        assert regions["orders"].sum() == expected < q.kpis(c, f)["orders"]
        assert regions["latitude"].notna().all()


def test_health_numbers_come_from_the_audit_tables(con, warehouse):
    recon = q.reconciliation(con)
    assert (
        recon["rows_read"].sum()
        == con.execute("select sum(rows_read) from audit.reconciliation").fetchone()[0]
    )
    assert recon["batches_not_closing"].sum() == 0
    raw_rows = sum(
        con.execute(f"select count(*) from raw.{t}").fetchone()[0]
        for (t,) in con.execute(
            "select table_name from information_schema.tables "
            "where table_schema = 'raw' and table_name != '_rejected'"
        ).fetchall()
    )
    assert q.last_load(con)["rows_in_raw"] == raw_rows
    assert len(q.rules(con)) > 0


def test_score_is_the_one_stored_with_this_warehouse(con, warehouse):
    from ecommerce_elt import dq_report

    tests = q.dq_results(con)
    page = (warehouse.parent / "reports" / "dq_report.html").read_text()
    assert len(tests) > 0
    assert f">{dq_report.score(tests):.1f}<" in page  # same run as the HTML report


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ([1, 2, 100, 90, 95, 1], (2, 4)),  # sparse edges left out
        ([100, 5, 100, 100], (2, 3)),  # longest run wins
        ([3], (0, 0)),  # a single month
        ([100, 10, 100], (0, 2)),  # exactly 10% of the peak still counts
    ],
)
def test_default_months(counts, expected):
    months = [date(2020 + i // 12, i % 12 + 1, 1) for i in range(len(counts))]
    with duckdb.connect() as c:
        c.execute("create schema marts")
        c.execute("create table marts.metrics_monthly (purchase_month date, orders int)")
        c.executemany(
            "insert into marts.metrics_monthly values (?, ?)",
            list(zip(months, counts, strict=True)),
        )
        assert q.default_months(c) == (months[expected[0]], months[expected[1]])


# ---- the app itself ------------------------------------------------------------------------


def _app(monkeypatch, warehouse: Path) -> AppTest:
    monkeypatch.setenv("DUCKDB_PATH", str(warehouse))
    return AppTest.from_file(APP, default_timeout=60)


def test_sales_page_renders(monkeypatch, warehouse, con):
    at = _app(monkeypatch, warehouse).run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    k = q.kpis(con, q.Filters(*q.default_months(con)))
    assert metrics["Valid sales"] == f"{k['orders']:,}"
    assert metrics["Revenue (items + freight)"] == f"R$ {float(k['revenue']):,.2f}"


def test_health_page_renders(monkeypatch, warehouse):
    at = _app(monkeypatch, warehouse)
    at.run()
    at.switch_page("pages/health.py").run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "Quality score" in labels and "Batches not reconciling" in labels
    assert any("every batch closes" in s.value for s in at.success)


def test_missing_warehouse_shows_a_hint(monkeypatch, tmp_path):
    at = _app(monkeypatch, tmp_path / "nothing.duckdb").run()
    assert not at.exception
    assert any("make run" in w.value for w in at.warning)


def test_open_dashboard_does_not_block_the_pipeline(warehouse):
    """The dashboard runs in its own process; while it stays open, the loader in another
    process must still be able to open the warehouse read-write."""
    script = (
        "import sys\nfrom streamlit.testing.v1 import AppTest\n"
        f"at = AppTest.from_file({APP!r}, default_timeout=60).run()\n"
        "assert not at.exception, at.exception\n"
        "print('rendered', flush=True)\nsys.stdin.readline()\n"
    )
    env = {**os.environ, "DUCKDB_PATH": str(warehouse)}
    app = subprocess.Popen([sys.executable, "-c", script], env=env, text=True,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # fmt: skip
    try:
        assert app.stdout.readline().strip() == "rendered"
        with duckdb.connect(str(warehouse)) as c:  # read-write, as the loader opens it
            assert c.execute("select 1").fetchone() == (1,)
    finally:
        app.communicate("\n", timeout=60)
