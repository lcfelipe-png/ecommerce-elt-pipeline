"""Synthetic generator: deterministic, schema-compatible, and the ground truth is exact."""

import csv
from collections import Counter
from datetime import datetime

import pytest

from ecommerce_elt.sources.olist import TABLE_BY_NAME, TABLES
from ecommerce_elt.synthetic import DEFECT_TABLES, DEFECT_TYPES, GROUND_TRUTH_FILE, generate


def _read(path):
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _truth(dir_):
    return _read(dir_ / GROUND_TRUTH_FILE)


def test_same_seed_gives_identical_bytes(tmp_path):
    generate(tmp_path / "a", n_orders=80, seed=1, defects_per_type=2)
    generate(tmp_path / "b", n_orders=80, seed=1, defects_per_type=2)
    for name in [t.filename for t in TABLES] + [GROUND_TRUTH_FILE]:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name


def test_different_seed_gives_different_data(tmp_path):
    generate(tmp_path / "a", n_orders=80, seed=1, defects_per_type=2)
    generate(tmp_path / "b", n_orders=80, seed=2, defects_per_type=2)
    f = "olist_orders_dataset.csv"
    assert (tmp_path / "a" / f).read_bytes() != (tmp_path / "b" / f).read_bytes()


def test_headers_match_catalog(synthetic_dir):
    for t in TABLES:
        with (synthetic_dir / t.filename).open(encoding="utf-8") as fh:
            assert tuple(next(csv.reader(fh))) == t.columns, t.name


def test_every_defect_type_injected_exactly_n_times(synthetic_dir):
    counts = Counter(r["defect"] for r in _truth(synthetic_dir))
    assert counts == {d: 4 for d in DEFECT_TYPES}


def test_ground_truth_points_at_the_right_row(synthetic_dir):
    for r in _truth(synthetic_dir):
        assert r["table"] == DEFECT_TABLES[r["defect"]]
        table = TABLE_BY_NAME[r["table"]]
        row = _read(synthetic_dir / table.filename)[int(r["row_number"]) - 1]
        assert "|".join(row[k] for k in table.key) == r["row_key"]


def test_defects_are_really_in_the_rows(synthetic_dir):
    """Re-check each injected value from the file, independently of the profiler."""
    orders = {o["order_id"] for o in _read(synthetic_dir / "olist_orders_dataset.csv")}
    customers = {c["customer_id"] for c in _read(synthetic_dir / "olist_customers_dataset.csv")}
    for r in _truth(synthetic_dir):
        table = TABLE_BY_NAME[r["table"]]
        row = _read(synthetic_dir / table.filename)[int(r["row_number"]) - 1]
        match r["defect"]:
            case "invalid_status":
                assert row["order_status"] == "unknown_status"
            case "delivered_without_date":
                assert row["order_status"] == "delivered"
                assert row["order_delivered_customer_date"] == ""
            case "delivered_before_purchase":
                assert row["order_delivered_customer_date"] < row["order_purchase_timestamp"]
            case "non_iso_timestamp":
                datetime.strptime(row["order_purchase_timestamp"], "%d/%m/%Y %H:%M:%S")
            case "orphan_customer":
                assert row["customer_id"] not in customers
            case "negative_price":
                assert float(row["price"]) < 0
            case "malformed_decimal":
                assert "," in row["price"]
            case "orphan_order_item":
                assert row["order_id"] not in orders
            case "review_score_out_of_range":
                assert row["review_score"] in ("0", "6")
            case "invalid_state":
                assert row["customer_state"] == "XX"
            case "category_without_translation":
                assert row["product_category_name"] == "categoria_sem_traducao"
            case "payment_mismatch" | "duplicate_review":
                pass  # needs the whole table; covered by test_profiling


def test_zero_defects_gives_empty_ground_truth(tmp_path):
    assert generate(tmp_path, n_orders=50, seed=3, defects_per_type=0) == []
    assert _truth(tmp_path) == []


def test_too_few_orders_for_defects_fails_loudly(tmp_path):
    with pytest.raises(ValueError, match="not enough orders"):
        generate(tmp_path, n_orders=10, seed=3, defects_per_type=5)


def test_negative_defect_count_rejected(tmp_path):
    with pytest.raises(ValueError):
        generate(tmp_path, n_orders=10, defects_per_type=-1)
