"""Profile the raw Olist CSVs with DuckDB before any cleaning.

Every file is read with all columns as text, so nothing is lost or coerced: a value that does
not parse as a number or date is itself a finding. Output is a Markdown report.

Usage:
    python -m ecommerce_elt.profiling --source-dir data/raw/olist --out docs/profiling/olist.md
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from ecommerce_elt.sources.olist import TABLES

VALID_STATUSES = (
    "delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created",
    "approved",
)  # fmt: skip
BR_STATES = tuple(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
)
ISO_TS = r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"


def _in_list(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


# name -> (table, description, SQL returning one integer)
CHECKS: dict[str, tuple[str, str, str]] = {
    "invalid_status": ("orders", "order_status outside the documented Olist values",
        f"select count(*) from orders where order_status not in ({_in_list(VALID_STATUSES)})"),
    "delivered_without_date": ("orders", "status 'delivered' but no customer delivery date",
        "select count(*) from orders where order_status = 'delivered' "
        "and order_delivered_customer_date is null"),
    "delivered_before_purchase": ("orders", "customer delivery date earlier than purchase",
        f"select count(*) from orders where regexp_matches(order_purchase_timestamp, '{ISO_TS}') "
        f"and regexp_matches(order_delivered_customer_date, '{ISO_TS}') "
        "and order_delivered_customer_date::timestamp < order_purchase_timestamp::timestamp"),
    "non_iso_timestamp": ("orders", "purchase timestamp not in 'YYYY-MM-DD hh:mm:ss'",
        f"select count(*) from orders where not regexp_matches(order_purchase_timestamp, "
        f"'{ISO_TS}')"),
    "orphan_customer": ("orders", "customer_id not found in customers",
        "select count(*) from orders o where not exists "
        "(select 1 from customers c where c.customer_id = o.customer_id)"),
    "orphan_order_item": ("order_items", "order_id not found in orders",
        "select count(*) from order_items i where not exists "
        "(select 1 from orders o where o.order_id = i.order_id)"),
    "orphan_product": ("order_items", "product_id not found in products",
        "select count(*) from order_items i where not exists "
        "(select 1 from products p where p.product_id = i.product_id)"),
    "orphan_seller": ("order_items", "seller_id not found in sellers",
        "select count(*) from order_items i where not exists "
        "(select 1 from sellers s where s.seller_id = i.seller_id)"),
    "negative_price": ("order_items", "price below zero",
        "select count(*) from order_items where try_cast(price as double) < 0"),
    "malformed_decimal": ("order_items", "price or freight present but not a valid number",
        "select count(*) from order_items where "
        "(price is not null and try_cast(price as double) is null) or "
        "(freight_value is not null and try_cast(freight_value as double) is null)"),
    "payment_mismatch": ("order_payments",
        "orders whose payments differ from items + freight by more than 0.01",
        # decimal, not double: with doubles a difference of exactly 0.01 sometimes compares
        # as 0.010000000000005 > 0.01 (found in step E4: 77 such orders in Olist)
        "with i as (select order_id, sum(try_cast(price as decimal(14, 2)) "
        "+ try_cast(freight_value as decimal(14, 2))) v, "
        "bool_and(try_cast(price as decimal(14, 2)) is not null "
        "and try_cast(freight_value as decimal(14, 2)) is not null) ok "
        "from order_items group by 1), "
        "p as (select order_id, sum(try_cast(payment_value as decimal(14, 2))) v "
        "from order_payments group by 1) select count(*) from p join i using (order_id) "
        "where i.ok and abs(p.v - i.v) > 0.01"),
    "order_without_items": ("orders", "orders with no row in order_items",
        "select count(*) from orders o where not exists "
        "(select 1 from order_items i where i.order_id = o.order_id)"),
    "order_without_payment": ("orders", "orders with no row in order_payments",
        "select count(*) from orders o where not exists "
        "(select 1 from order_payments p where p.order_id = o.order_id)"),
    "orphan_payment": ("order_payments", "order_id not found in orders",
        "select count(*) from order_payments p where not exists "
        "(select 1 from orders o where o.order_id = p.order_id)"),
    "review_score_out_of_range": ("order_reviews", "review_score not an integer 1 to 5",
        "select count(*) from order_reviews where "
        "coalesce(try_cast(review_score as integer) not between 1 and 5, true)"),
    "duplicate_review": ("order_reviews", "extra rows with the same (review_id, order_id)",
        "select count(*) - count(distinct (review_id, order_id)) from order_reviews"),
    "review_id_reused": ("order_reviews", "review_id shared by more than one order",
        "select count(*) from (select review_id from order_reviews group by 1 "
        "having count(distinct order_id) > 1)"),
    "orphan_review": ("order_reviews", "order_id not found in orders",
        "select count(*) from order_reviews r where not exists "
        "(select 1 from orders o where o.order_id = r.order_id)"),
    "invalid_state": ("customers", "customer_state not a Brazilian UF",
        f"select count(*) from customers where customer_state not in ({_in_list(BR_STATES)})"),
    "category_without_translation": ("products",
        "product_category_name not found in the translation table",
        "select count(*) from products p where product_category_name is not null and not exists "
        "(select 1 from product_category_name_translation t "
        "where t.product_category_name = p.product_category_name)"),
    "product_without_category": ("products", "product_category_name is empty",
        "select count(*) from products where product_category_name is null"),
    "geolocation_exact_duplicates": ("geolocation", "rows repeated in every column",
        "select count(*) - (select count(*) from (select distinct * from geolocation)) "
        "from geolocation"),
}  # fmt: skip


@dataclass
class TableProfile:
    name: str
    filename: str
    rows: int
    header_ok: bool
    header: list[str]
    nulls: dict[str, int]
    duplicate_keys: int | None  # None when the table has no natural key


@dataclass
class Profile:
    source_dir: Path
    tables: list[TableProfile] = field(default_factory=list)
    checks: dict[str, int | None] = field(default_factory=dict)  # None = could not run


def _load_tables(con: duckdb.DuckDBPyConnection, source_dir: Path) -> None:
    """Copy each CSV into an in-memory text table.

    Tables, not views: with views, DuckDB 2.0.1 pushed a ``try_cast`` inside an aggregate down
    into the CSV scan as a strict cast and failed on "499,23" (seen in step E1).
    """
    for t in TABLES:
        path = str(source_dir / t.filename).replace("'", "''")
        con.execute(
            f"create or replace table {t.name} as select * from read_csv('{path}', "
            "header = true, all_varchar = true, delim = ',', quote = '\"', escape = '\"')"
        )


def run_profile(source_dir: Path) -> Profile:
    """Profile the 9 Olist files in ``source_dir``."""
    con = duckdb.connect()
    _load_tables(con, source_dir)
    profile = Profile(source_dir)
    for t in TABLES:
        header = [r[0] for r in con.execute(f"describe {t.name}").fetchall()]
        rows = con.execute(f"select count(*) from {t.name}").fetchone()[0]
        nulls = {
            col: con.execute(f'select count(*) from {t.name} where "{col}" is null').fetchone()[0]
            for col in header
        }
        dup = None
        if t.key and set(t.key) <= set(header):
            cols = ", ".join(t.key)
            dup = con.execute(
                f"select count(*) - count(distinct ({cols})) from {t.name}"
            ).fetchone()[0]
        profile.tables.append(
            TableProfile(t.name, t.filename, rows, tuple(header) == t.columns, header, nulls, dup)
        )
    for name, (_, _, sql) in CHECKS.items():
        try:
            profile.checks[name] = con.execute(sql).fetchone()[0]
        except duckdb.BinderException:  # a column is missing: the header did not match
            profile.checks[name] = None
    con.close()
    return profile


def to_markdown(profile: Profile, title: str) -> str:
    """Render the profile as a Markdown report."""
    total = sum(t.rows for t in profile.tables)
    lines = [
        f"# {title}",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d} by `python -m ecommerce_elt.profiling` "
        f"from `{profile.source_dir.name}/`. All columns read as text; nothing was cleaned.",
        "",
        "## Tables",
        "",
        "| Table | Rows | Header matches catalog | Duplicate keys | Columns with nulls |",
        "|---|---:|:---:|---:|---|",
    ]
    for t in profile.tables:
        nulls = ", ".join(f"{c} ({n:,})" for c, n in t.nulls.items() if n) or "none"
        dup = "n/a (no key)" if t.duplicate_keys is None else f"{t.duplicate_keys:,}"
        header = "yes" if t.header_ok else f"**no**: {t.header}"
        lines.append(f"| {t.name} | {t.rows:,} | {header} | {dup} | {nulls} |")
    lines += [f"| **total** | **{total:,}** | | | |", "", "## Quality checks", "",
              "| Check | Table | What it counts | Count |", "|---|---|---|---:|"]  # fmt: skip
    for name, (table, desc, _) in CHECKS.items():
        value = profile.checks[name]
        shown = "**not run** (column missing, see header)" if value is None else f"{value:,}"
        lines.append(f"| `{name}` | {table} | {desc} | {shown} |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-dir", type=Path, default=Path("data/raw/olist"))
    parser.add_argument("--out", type=Path, default=Path("docs/profiling/olist_raw_profile.md"))
    parser.add_argument("--title", default="Raw data profile: Olist")
    args = parser.parse_args(argv)
    profile = run_profile(args.source_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_markdown(profile, args.title), encoding="utf-8")
    print(f"profile written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
