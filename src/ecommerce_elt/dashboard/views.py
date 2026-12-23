"""The two dashboard pages (layout only; app.py wires them into a Streamlit app).

All numbers come from ecommerce_elt.dashboard.queries (tested against direct SQL); this file
only lays them out. Everything renders offline: no map tiles, fonts or scripts from the web.
"""

from __future__ import annotations

from contextlib import contextmanager

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from ecommerce_elt import dq_report
from ecommerce_elt.dashboard import queries as q
from ecommerce_elt.settings import load_settings

BLUE = "#257de0"  # one measure per chart, so one hue (series slot 1)
ORANGE = "#f47230"  # second series (quarantined rows), slot 2
SEQUENTIAL = ["#cfe2f8", "#8cbcf0", "#4f97e6", "#257de0", "#0f4f9c"]  # light -> dark blue


def _style(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=10, r=10, t=30, b=10),
        font=dict(size=13), hoverlabel=dict(bgcolor="white"), showlegend=False,
    )  # fmt: skip
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridcolor="#eaeef2", title=None)
    return fig


def _brl(value) -> str:
    if value is None:
        return "n/a"
    return f"R$ {float(value):,.2f}"


def _int(value) -> str:
    return "n/a" if value is None else f"{int(value):,}"


@contextmanager
def _warehouse():
    """A read-only connection for one page render, closed right after.

    DuckDB lets one process write a file at a time, and even a read-only connection from
    another process blocks the writer. Holding a connection between renders would make
    `make run` fail while the dashboard is open; this way it waits at most one render.
    """
    s = load_settings()
    if not s.duckdb_path.exists():
        st.warning(f"No warehouse at `{s.duckdb_path}`. Run `make run` first.")
        st.stop()
    con = q.connect(s.duckdb_path)
    try:
        if not q.has_marts(con):
            st.warning("The warehouse has no marts yet. Run `make run` first.")
            st.stop()
        yield s, con
    finally:
        con.close()


def _filters(con) -> q.Filters:
    first, last = q.month_range(con)
    months = list(_months(first, last))
    with st.container(horizontal=True):
        start, end = st.select_slider(
            "Purchase months", options=months, value=q.default_months(con),
            format_func=lambda d: d.strftime("%b %Y"),
        )  # fmt: skip
        chosen = st.multiselect("Customer states", q.states(con), placeholder="All states")
    if (start, end) != (first, last):
        st.caption(
            f"Data covers {first:%b %Y} to {last:%b %Y}; the default range leaves out the "
            "sparse first and last months. Widen the slider to include them."
        )
    return q.Filters(start, end, tuple(chosen))


def _months(first, last):
    y, m = first.year, first.month
    while (y, m) <= (last.year, last.month):
        yield first.replace(year=y, month=m, day=1)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


# ---- pages ---------------------------------------------------------------------------------


def business() -> None:
    with _warehouse() as (s, con):
        st.title("Sales")
        f = _filters(con)
        k = q.kpis(con, f)
        if not k["orders"]:
            st.info("No valid sales for these filters.")
            return
        top, bottom = st.columns(3), st.columns(3)
        top[0].metric("Valid sales", _int(k["orders"]))
        top[1].metric("Revenue (items + freight)", _brl(k["revenue"]))
        top[2].metric("Average ticket", _brl(k["avg_ticket"]))
        on_time = k["on_time_rate"]
        bottom[0].metric("Delivered on time", "n/a" if on_time is None else f"{on_time:.1%}")
        days = k["avg_delivery_days"]
        bottom[1].metric("Days to deliver", "n/a" if days is None else f"{days:.1f}")
        score = k["avg_review_score"]
        bottom[2].metric("Review score", "n/a" if score is None else f"{score:.2f} / 5")
        st.caption(
            "Valid sale = order not canceled or unavailable. On time = delivered on or before the "
            "estimated date. Definitions: decision 016."
        )

        monthly = q.monthly(con, f)
        left, right = st.columns(2)
        with left:
            st.subheader("Revenue per month")
            fig = px.line(monthly, x="purchase_month", y="revenue", markers=True,
                          color_discrete_sequence=[BLUE])  # fmt: skip
            fig.update_traces(
                line_width=2, marker_size=8,
                hovertemplate="%{x|%b %Y}<br>R$ %{y:,.2f}<extra></extra>",
            )  # fmt: skip
            fig.update_yaxes(tickprefix="R$ ")
            st.plotly_chart(_style(fig), width="stretch")
        with right:
            st.subheader("Valid sales per month")
            fig = px.bar(monthly, x="purchase_month", y="orders", color_discrete_sequence=[BLUE])
            fig.update_traces(hovertemplate="%{x|%b %Y}<br>%{y:,} orders<extra></extra>")
            st.plotly_chart(_style(fig), width="stretch")

        left, right = st.columns(2)
        with left:
            st.subheader("Where customers are")
            regions = q.regions(con, f)
            fig = px.scatter(
                regions, x="longitude", y="latitude", size="orders", color="orders",
                color_continuous_scale=SEQUENTIAL, size_max=28,
                hover_data={"zip_region": True, "state": True, "orders": ":,", "revenue": ":,.2f",
                            "latitude": False, "longitude": False},
            )  # fmt: skip
            fig.update_traces(marker=dict(line=dict(width=1, color="white")))
            fig.update_yaxes(scaleanchor="x", scaleratio=1, showgrid=False, visible=False)
            fig.update_xaxes(visible=False)
            fig = _style(fig, height=460)
            fig.update_layout(coloraxis_colorbar=dict(title="Orders"))
            st.plotly_chart(fig, width="stretch")
            st.caption(
                "One dot per 3-digit zip region at its rounded coordinates (personal data is "
                "masked in the marts). No map tiles: the outline of Brazil is the data itself."
            )
        with right:
            st.subheader("Revenue by customer state")
            states = q.by_state(con, f).sort_values("revenue")
            fig = px.bar(states, x="revenue", y="state", orientation="h",
                         color_discrete_sequence=[BLUE],
                         hover_data={"orders": ":,", "avg_delivery_days": True})  # fmt: skip
            fig.update_traces(hovertemplate="%{y}<br>R$ %{x:,.2f}<br>%{customdata[0]:,} orders"
                              "<br>%{customdata[1]} days to deliver<extra></extra>")  # fmt: skip
            fig.update_xaxes(tickprefix="R$ ")
            st.plotly_chart(_style(fig, height=max(320, 22 * len(states))), width="stretch")

        st.subheader("Top 10 categories by revenue")
        cats = q.categories(con, f).sort_values("revenue")
        fig = px.bar(
            cats, x="revenue", y="category", orientation="h", color_discrete_sequence=[BLUE]
        )
        fig.update_traces(hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>")
        fig.update_xaxes(tickprefix="R$ ")
        st.plotly_chart(_style(fig, height=380), width="stretch")

        with st.expander("Data behind the charts"):
            st.dataframe(monthly, hide_index=True)
            st.dataframe(q.by_state(con, f), hide_index=True)
            st.dataframe(q.categories(con, f), hide_index=True)


def health() -> None:
    with _warehouse() as (s, con):
        st.title("Data health")

        tests = q.dq_results(con)
        total = dq_report.score(tests)
        run_at = q.dq_run_at(con)
        recon = q.reconciliation(con)
        load = q.last_load(con)
        not_closing = int(recon["batches_not_closing"].sum())

        cols = st.columns(4)
        if total is None:
            cols[0].metric("Quality score", "n/a")
        else:
            cols[0].metric(
                "Quality score", f"{total:.1f} / 100",
                help="dbt tests passed, weighted error = 3, warn = 1 (dq_report)",
            )  # fmt: skip
        cols[1].metric("Rows in raw", _int(load["rows_in_raw"]))
        cols[2].metric("Rows rejected at load", _int(load["rows_rejected"]))
        cols[3].metric("Batches not reconciling", _int(not_closing))
        if not_closing:
            st.error(f"Reconciliation: {not_closing} entity-batches do not close. "
                     "See the table below.")  # fmt: skip
        else:
            st.success("Reconciliation: every batch closes (rows read = rejected + quarantined "
                       "+ published, and no money lost).")  # fmt: skip
        st.caption(
            f"Last load attempt {load['last_attempt_at']:%Y-%m-%d %H:%M} on {_int(load['files'])} "
            f"files ({load['files_failed']} failed)."
            + (f" dbt tests run: {run_at[:16].replace('T', ' ')} UTC." if run_at else "")
        )

        st.subheader("Reconciliation by table")
        st.dataframe(recon, hide_index=True, width="stretch", column_config={
            c: st.column_config.NumberColumn(format="localized") for c in recon.columns[1:]
        })  # fmt: skip

        st.subheader("Orders per daily batch: published and quarantined")
        batches = q.reconciliation_by_batch(con)
        fig = go.Figure()
        fig.add_bar(x=batches["batch_date"], y=batches["rows_published"], name="Published",
                    marker_color=BLUE,
                    hovertemplate="%{x|%Y-%m-%d}<br>%{y:,} published<extra></extra>")  # fmt: skip
        fig.add_bar(x=batches["batch_date"], y=batches["rows_quarantined"], name="Quarantined",
                    marker_color=ORANGE,
                    hovertemplate="%{x|%Y-%m-%d}<br>%{y:,} quarantined<extra></extra>")  # fmt: skip
        fig = _style(fig)
        fig.update_layout(barmode="stack", bargap=0, showlegend=True,
                          legend=dict(orientation="h", y=1.12, x=0))  # fmt: skip
        st.plotly_chart(fig, width="stretch")

        st.subheader("Quality rules: rows hit")
        rules = q.rules(con)
        st.dataframe(rules, hide_index=True, width="stretch")
        st.caption("block = row goes to quarantine and is not published; warn = row is published "
                   "and flagged. Rule catalog: decision 015.")  # fmt: skip

        st.subheader("dbt tests not passing")
        if not tests:
            st.info("No dbt test results stored with this warehouse yet: run `make run`.")
        else:
            failing = [(t.table, t.name, t.severity, t.status, t.failures)
                       for t in tests if not t.passed]  # fmt: skip
            if failing:
                st.dataframe(
                    {"table": [r[0] for r in failing], "test": [r[1] for r in failing],
                     "severity": [r[2] for r in failing], "status": [r[3] for r in failing],
                     "rows": [r[4] for r in failing]},
                    hide_index=True, width="stretch",
                )  # fmt: skip
            else:
                st.write(f"All {len(tests)} tests passed.")
