"""Daily batch split: every row lands in exactly one batch and the counts reconcile."""

import csv

import pytest

from ecommerce_elt import batching
from ecommerce_elt.batching import REFERENCE_BATCH, UNASSIGNED_BATCH
from ecommerce_elt.sources.olist import TABLES, BatchRole


@pytest.mark.parametrize(
    "ts, batch",
    [
        ("2017-10-02 10:56:33", "2017-10-02"),
        ("02/10/2017 10:56:33", "2017-10-02"),  # Brazilian format
        (" 2017-10-02", "2017-10-02"),
        ("2017-02-30 10:00:00", UNASSIGNED_BATCH),  # impossible date
        ("", UNASSIGNED_BATCH),
        ("yesterday", UNASSIGNED_BATCH),
    ],
)
def test_purchase_batch(ts, batch):
    assert batching.purchase_batch(ts) == batch


@pytest.fixture(scope="module")
def landing(synthetic_dir, tmp_path_factory):
    out = tmp_path_factory.mktemp("landing")
    manifest = batching.split_dataset(synthetic_dir, out)
    return out, manifest


def _rows(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_split_reconciles_per_table(synthetic_dir, landing):
    out, manifest = landing
    for table, (source, batched) in batching.reconcile(synthetic_dir, out).items():
        assert source == batched > 0, table
        assert manifest.source_counts[table] == source
        assert sum(b.get(table, 0) for b in manifest.batches.values()) == source


def test_children_follow_their_order(landing):
    out, _ = landing
    for batch in batching.list_batches(out):
        if batch in (REFERENCE_BATCH, UNASSIGNED_BATCH):
            continue
        orders = {r["order_id"] for r in _rows(out / batch / "orders.csv")}
        for child in ("order_items", "order_payments", "order_reviews"):
            path = out / batch / f"{child}.csv"
            if path.exists():
                assert {r["order_id"] for r in _rows(path)} <= orders, (batch, child)


def test_orders_in_brazilian_date_format_are_dated(synthetic_dir, landing):
    out, _ = landing
    unassigned = out / UNASSIGNED_BATCH / "orders.csv"
    assert not unassigned.exists() or _rows(unassigned) == []


def test_orphan_items_go_to_unassigned(synthetic_dir, landing):
    out, _ = landing
    with (synthetic_dir / "ground_truth.csv").open(encoding="utf-8") as fh:
        orphans = {r["row_key"].split("|")[0] for r in csv.DictReader(fh)
                   if r["defect"] == "orphan_order_item"}  # fmt: skip
    got = {r["order_id"] for r in _rows(out / UNASSIGNED_BATCH / "order_items.csv")}
    assert got == orphans


def test_reference_tables_go_whole_to_reference(landing):
    out, manifest = landing
    refs = {t.name for t in TABLES if t.role is BatchRole.REFERENCE}
    assert set(manifest.batches[REFERENCE_BATCH]) == refs
    for batch, counts in manifest.batches.items():
        if batch != REFERENCE_BATCH:
            assert not refs & set(counts), batch


def test_resplit_clears_old_batches_only(synthetic_dir, tmp_path):
    (tmp_path / "1999-01-01").mkdir()
    (tmp_path / "keep_me.txt").write_text("not a batch")
    batching.split_dataset(synthetic_dir, tmp_path)
    assert not (tmp_path / "1999-01-01").exists()
    assert (tmp_path / "keep_me.txt").exists()


def test_split_is_deterministic(synthetic_dir, tmp_path):
    a = batching.split_dataset(synthetic_dir, tmp_path / "a").to_json()
    b = batching.split_dataset(synthetic_dir, tmp_path / "b").to_json()
    assert a == b
