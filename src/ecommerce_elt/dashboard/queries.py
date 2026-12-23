"""Every number the dashboard shows, as plain SQL on the marts and audit tables.

The Streamlit pages only draw what these functions return, so the tests can compare each
number with an independent query (and with the dbt metrics) without starting a browser.
Definitions follow decision 016; filters are a month range and a list of customer states
(empty list = all states).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd


@dataclass(frozen=True)
class Filters:
    month_from: date
    month_to: date
    states: tuple[str, ...] = ()

    def params(self) -> list:
        return [self.month_from, self.month_to, list(self.states)]


# valid sales of the filtered months and states, one row per order
_ORDERS = """
    select f.*, c.state as customer_state, date_trunc('month', f.purchase_date) as purchase_month
    from marts.fct_orders as f
    inner join marts.dim_customer as c on f.customer_unique_id = c.customer_unique_id
    where f.is_valid_sale
      and date_trunc('month', f.purchase_date) between ? and ?
      and (len(?::varchar[]) = 0 or list_contains(?::varchar[], c.state))
"""


def connect(path: Path) -> duckdb.DuckDBPyConnection:
    """Read-only: the dashboard can never change the warehouse."""
    return duckdb.connect(str(path), read_only=True)


def _orders_params(f: Filters) -> list:
    return [f.month_from, f.month_to, list(f.states), list(f.states)]


def has_marts(con) -> bool:
    return (
        con.execute(
            "select count(*) from information_schema.tables "
            "where table_schema = 'marts' and table_name = 'fct_orders'"
        ).fetchone()[0]
        == 1
    )


def default_months(con, share: float = 0.1) -> tuple[date, date]:
    """Longest run of consecutive months with at least `share` of the busiest month's sales.

    Olist starts with a few test-like months (Sep-Dec 2016) and ends with a one-order month;
    shown by default they look like a collapse. The slider still reaches every month.
    """
    rows = con.execute(
        "select purchase_month, sum(orders) from marts.metrics_monthly group by 1 order by 1"
    ).fetchall()
    if not rows:
        raise ValueError("no sales in marts.metrics_monthly")
    floor = share * max(n for _, n in rows)
    best, run = (rows[0][0], rows[0][0]), None
    for month, n in rows:
        run = (run[0] if run else month, month) if n >= floor else None
        if run and (run[1] - run[0]) > (best[1] - best[0]):
            best = run
    return best


def month_range(con) -> tuple[date, date]:
    first, last = con.execute(
        "select min(purchase_month), max(purchase_month) from marts.metrics_monthly"
    ).fetchone()
    return first, last


def states(con) -> list[str]:
    return [r[0] for r in con.execute(
        "select distinct customer_state from marts.metrics_monthly order by 1"
    ).fetchall()]  # fmt: skip


def kpis(con, f: Filters) -> dict:
    row = con.execute(
        f"""
        select
            count(*) as orders,
            coalesce(sum(order_value), 0) as revenue,
            round(sum(order_value) / nullif(count(*), 0), 2) as avg_ticket,
            round(avg(case when is_on_time then 1.0 else 0.0 end) filter (where is_delivered), 4)
                as on_time_rate,
            round(avg(delivery_days) filter (where is_delivered), 2) as avg_delivery_days,
            round(avg(review_score), 2) as avg_review_score,
            count(distinct customer_unique_id) as customers
        from ({_ORDERS})
        """,
        _orders_params(f),
    ).fetchone()
    keys = ("orders", "revenue", "avg_ticket", "on_time_rate", "avg_delivery_days",
            "avg_review_score", "customers")  # fmt: skip
    return dict(zip(keys, row, strict=True))


def monthly(con, f: Filters) -> pd.DataFrame:
    return con.execute(
        f"""
        select purchase_month, count(*) as orders, sum(order_value) as revenue,
               round(avg(case when is_on_time then 1.0 else 0.0 end) filter (where is_delivered), 4)
                   as on_time_rate
        from ({_ORDERS})
        group by purchase_month
        order by purchase_month
        """,
        _orders_params(f),
    ).df()


def by_state(con, f: Filters) -> pd.DataFrame:
    return con.execute(
        f"""
        select customer_state as state, count(*) as orders, sum(order_value) as revenue,
               round(avg(delivery_days) filter (where is_delivered), 1) as avg_delivery_days
        from ({_ORDERS})
        group by customer_state
        order by revenue desc
        """,
        _orders_params(f),
    ).df()


def regions(con, f: Filters) -> pd.DataFrame:
    """Orders per 3-digit zip region, at the region's mean (already rounded) coordinates."""
    return con.execute(
        f"""
        select c.zip_code_prefix as zip_region, any_value(c.state) as state,
               round(avg(c.latitude), 2) as latitude, round(avg(c.longitude), 2) as longitude,
               count(*) as orders, sum(o.order_value) as revenue
        from ({_ORDERS}) as o
        inner join marts.dim_customer as c on o.customer_unique_id = c.customer_unique_id
        where c.latitude is not null
        group by c.zip_code_prefix
        """,
        _orders_params(f),
    ).df()


def categories(con, f: Filters, top: int = 10) -> pd.DataFrame:
    return con.execute(
        """
        select p.category, count(distinct i.order_id) as orders,
               sum(i.price + i.freight_value) as revenue
        from marts.fct_order_items as i
        inner join marts.dim_product as p on i.product_id = p.product_id
        inner join marts.dim_customer as c on i.customer_unique_id = c.customer_unique_id
        where i.is_valid_sale
          and date_trunc('month', i.purchase_date) between ? and ?
          and (len(?::varchar[]) = 0 or list_contains(?::varchar[], c.state))
        group by p.category
        order by revenue desc
        limit ?
        """,
        [*_orders_params(f), top],
    ).df()


# ---- data health ---------------------------------------------------------------------------


def reconciliation(con) -> pd.DataFrame:
    return con.execute(
        """
        select entity, count(*) as batches, sum(rows_read)::bigint as rows_read,
               sum(rows_rejected)::bigint as rejected,
               sum(rows_quarantined)::bigint as quarantined,
               sum(rows_published)::bigint as published,
               count(*) filter (where status != 'ok') as batches_not_closing
        from audit.reconciliation
        group by entity
        order by rows_read desc
        """
    ).df()


def reconciliation_by_batch(con) -> pd.DataFrame:
    """Order rows per daily batch: what was published and what went to quarantine."""
    return con.execute(
        """
        select try_cast(batch_id as date) as batch_date, rows_published, rows_quarantined,
               rows_rejected, status
        from audit.reconciliation
        where entity = 'orders' and try_cast(batch_id as date) is not null
        order by batch_date
        """
    ).df()


def rules(con) -> pd.DataFrame:
    return con.execute(
        """
        select rule_id, entity, severity, description, rows_hit
        from quarantine.quality_rule_results
        order by rows_hit desc, rule_id
        """
    ).df()


def dq_results(con) -> list:
    """dbt test results stored by the pipeline with this warehouse (dq_report)."""
    from ecommerce_elt.dq_report import TestResult

    exists = con.execute(
        "select count(*) from information_schema.tables "
        "where table_schema = 'audit' and table_name = 'dq_test_results'"
    ).fetchone()[0]
    if not exists:
        return []
    rows = con.execute(
        "select test_name, table_name, severity, status, failures, message, run_at "
        "from audit.dq_test_results"
    ).fetchall()
    return [TestResult(unique_id=n, name=n, table=t, severity=sev, status=st, failures=f,
                       message=m) for n, t, sev, st, f, m, _ in rows]  # fmt: skip


def dq_run_at(con) -> str | None:
    try:
        return con.execute("select max(run_at) from audit.dq_test_results").fetchone()[0]
    except duckdb.CatalogException:
        return None


def last_load(con) -> dict:
    """Latest attempt of every source file (table x batch) and the rows it left in raw."""
    row = con.execute(
        """
        with latest as (
            select *
            from audit.load_log
            qualify row_number() over (
                partition by table_name, batch_id order by loaded_at desc) = 1
        ),
        current_data as (
            select *
            from audit.load_log
            where status = 'loaded'
            qualify row_number() over (
                partition by table_name, batch_id order by loaded_at desc) = 1
        )
        select
            (select max(loaded_at) from latest),
            (select count(*) from latest),
            (select count(*) from latest where status = 'failed'),
            (select coalesce(sum(rows_loaded), 0)::bigint from current_data),
            (select coalesce(sum(rows_rejected), 0)::bigint from current_data)
        """
    ).fetchone()
    keys = ("last_attempt_at", "files", "files_failed", "rows_in_raw", "rows_rejected")
    return dict(zip(keys, row, strict=True))
