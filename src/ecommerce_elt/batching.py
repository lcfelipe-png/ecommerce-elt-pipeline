"""Split the source CSVs into simulated daily batches (a "landing" folder).

Adapted from the earlier `pipe` project. Rules:

* orders go to the batch of their purchase date (ISO ``YYYY-MM-DD`` or Brazilian ``DD/MM/YYYY``);
* items, payments and reviews follow their order through ``order_id``;
* a customer follows the first order that references it;
* products, sellers, geolocation and the category translation go to the ``reference`` batch;
* anything that cannot be placed (unknown order, unreadable date) goes to ``unassigned``.

Nothing is dropped: ``manifest.json`` records the source and per-batch row counts, and
:func:`reconcile` recounts the files on disk.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from ecommerce_elt.sources.olist import PURCHASE_TIMESTAMP_COLUMN, TABLES, BatchRole, SourceTable

REFERENCE_BATCH = "reference"
UNASSIGNED_BATCH = "unassigned"
MANIFEST_NAME = "manifest.json"
_BATCH_DIR = re.compile(r"^(\d{4}-\d{2}-\d{2}|reference|unassigned)$")


@dataclass
class CsvData:
    """Header and rows of one CSV file, kept as raw strings."""

    header: list[str]
    rows: list[list[str]]

    def column(self, name: str) -> int:
        try:
            return self.header.index(name)
        except ValueError:
            raise KeyError(f"Column {name!r} not found in header {self.header}") from None


@dataclass
class Manifest:
    source_counts: dict[str, int] = field(default_factory=dict)
    batches: dict[str, dict[str, int]] = field(default_factory=dict)

    def to_json(self) -> str:
        ordered = sorted(self.batches, key=batch_sort_key)
        return json.dumps(
            {
                "source_row_counts": self.source_counts,
                "batches": [{"batch": b, "row_counts": self.batches[b]} for b in ordered],
            },
            indent=2,
        )


def batch_sort_key(batch: str) -> tuple[int, str]:
    """Load order: reference first, dated batches ascending, unassigned last."""
    if batch == REFERENCE_BATCH:
        return (0, batch)
    if batch == UNASSIGNED_BATCH:
        return (2, batch)
    return (1, batch)


def read_csv(path: Path) -> CsvData:
    """Read a UTF-8 CSV (BOM tolerated, multi-line fields kept) as raw strings."""
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        return CsvData(header, list(reader))


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def count_csv_rows(path: Path) -> int:
    """Count data rows (not physical lines: review texts span several lines)."""
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return max(sum(1 for _ in csv.reader(fh)) - 1, 0)


def purchase_batch(timestamp: str) -> str:
    """Daily batch name for a purchase timestamp, or ``unassigned`` if it cannot be read."""
    text = timestamp.strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return UNASSIGNED_BATCH


def _order_maps(orders: CsvData) -> tuple[dict[str, str], dict[str, str]]:
    """order_id -> batch and customer_id -> batch (first order wins)."""
    id_idx = orders.column("order_id")
    ts_idx = orders.column(PURCHASE_TIMESTAMP_COLUMN)
    cust_idx = orders.column("customer_id")
    by_order: dict[str, str] = {}
    by_customer: dict[str, str] = {}
    for row in orders.rows:
        if len(row) != len(orders.header):
            continue  # malformed row: it still lands in `unassigned` and is rejected at load
        batch = purchase_batch(row[ts_idx])
        by_order.setdefault(row[id_idx], batch)
        by_customer.setdefault(row[cust_idx], batch)
    return by_order, by_customer


def _group(data: CsvData, link_column: str, batch_of: dict[str, str]) -> dict[str, list]:
    idx = data.column(link_column)
    groups: dict[str, list] = defaultdict(list)
    for row in data.rows:
        key = row[idx] if idx < len(row) else None
        groups[batch_of.get(key, UNASSIGNED_BATCH)].append(row)
    return groups


def clear_batches(landing_dir: Path) -> None:
    """Remove batch folders and the manifest of a previous split (nothing else)."""
    if not landing_dir.exists():
        return
    for child in landing_dir.iterdir():
        if child.is_dir() and _BATCH_DIR.match(child.name):
            shutil.rmtree(child)
    (landing_dir / MANIFEST_NAME).unlink(missing_ok=True)


def split_dataset(source_dir: Path, landing_dir: Path) -> Manifest:
    """Split every source CSV into ``landing_dir/<batch>/<table>.csv`` and write the manifest."""
    clear_batches(landing_dir)
    manifest = Manifest()
    orders_table = next(t for t in TABLES if t.role is BatchRole.ORDERS)
    orders = read_csv(source_dir / orders_table.filename)
    by_order, by_customer = _order_maps(orders)
    link_maps = {
        BatchRole.ORDERS: by_order,
        BatchRole.CHILD_OF_ORDER: by_order,
        BatchRole.CHILD_OF_CUSTOMER: by_customer,
    }
    for table in TABLES:
        data = orders if table is orders_table else read_csv(source_dir / table.filename)
        manifest.source_counts[table.name] = len(data.rows)
        if table.role is BatchRole.REFERENCE:
            groups = {REFERENCE_BATCH: data.rows}
        else:
            groups = _group(data, _link(table), link_maps[table.role])
        for batch, rows in groups.items():
            write_csv(landing_dir / batch / f"{table.name}.csv", data.header, rows)
            manifest.batches.setdefault(batch, {})[table.name] = len(rows)
    (landing_dir / MANIFEST_NAME).write_text(manifest.to_json(), encoding="utf-8")
    return manifest


def _link(table: SourceTable) -> str:
    if table.link_column is None:
        raise ValueError(f"Table {table.name} needs a link column to be batched")
    return table.link_column


def list_batches(landing_dir: Path) -> list[str]:
    """Batch folders in load order."""
    names = [p.name for p in landing_dir.iterdir() if p.is_dir() and _BATCH_DIR.match(p.name)]
    return sorted(names, key=batch_sort_key)


def reconcile(source_dir: Path, landing_dir: Path) -> dict[str, tuple[int, int]]:
    """Recount source and batch files on disk: {table: (source_rows, batched_rows)}."""
    result: dict[str, tuple[int, int]] = {}
    for table in TABLES:
        source = count_csv_rows(source_dir / table.filename)
        batched = sum(count_csv_rows(p) for p in landing_dir.glob(f"*/{table.name}.csv"))
        result[table.name] = (source, batched)
    return result


def is_dated(batch: str) -> bool:
    try:
        date.fromisoformat(batch)
        return True
    except ValueError:
        return False
