"""Profiler: counts on synthetic data must equal the ground truth, and clean data gives zeros."""

import csv
import shutil
from collections import Counter
from pathlib import Path

import pytest

from ecommerce_elt.profiling import CHECKS, run_profile, to_markdown
from ecommerce_elt.sources.olist import TABLE_BY_NAME
from ecommerce_elt.synthetic import DEFECT_TYPES, GROUND_TRUTH_FILE, generate

REAL_OLIST = Path(__file__).resolve().parents[1] / "data" / "raw" / "olist"


def _truth_counts(dir_: Path) -> Counter:
    with (dir_ / GROUND_TRUTH_FILE).open(encoding="utf-8") as fh:
        return Counter(r["defect"] for r in csv.DictReader(fh))


def test_every_injected_defect_type_has_a_check():
    assert set(DEFECT_TYPES) <= set(CHECKS)


def test_checks_match_ground_truth(synthetic_dir):
    truth = _truth_counts(synthetic_dir)
    profile = run_profile(synthetic_dir)
    assert {k: v for k, v in profile.checks.items()} == {k: truth.get(k, 0) for k in CHECKS}


def test_clean_synthetic_data_has_no_findings(tmp_path):
    generate(tmp_path, n_orders=200, seed=11, defects_per_type=0)
    profile = run_profile(tmp_path)
    assert all(v == 0 for v in profile.checks.values()), profile.checks
    assert all(t.duplicate_keys in (0, None) for t in profile.tables)


def test_row_counts_include_injected_rows(synthetic_dir):
    profile = {t.name: t for t in run_profile(synthetic_dir).tables}
    for t in profile.values():
        with (synthetic_dir / TABLE_BY_NAME[t.name].filename).open(encoding="utf-8") as fh:
            assert t.rows == sum(1 for _ in csv.DictReader(fh)), t.name
    assert profile["order_reviews"].duplicate_keys == 4


def test_header_mismatch_is_reported(synthetic_dir, tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(synthetic_dir, copy)
    sellers = copy / TABLE_BY_NAME["sellers"].filename
    lines = sellers.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[0] = lines[0].replace("seller_state", "seller_uf")
    sellers.write_text("".join(lines), encoding="utf-8")
    tables = {t.name: t for t in run_profile(copy).tables}
    assert not tables["sellers"].header_ok
    assert tables["customers"].header_ok


def test_utf8_bom_header_is_still_recognised(synthetic_dir, tmp_path):
    """The real Olist translation file starts with a UTF-8 BOM."""
    copy = tmp_path / "copy"
    shutil.copytree(synthetic_dir, copy)
    f = copy / TABLE_BY_NAME["product_category_name_translation"].filename
    f.write_bytes(b"\xef\xbb\xbf" + f.read_bytes())
    tables = {t.name: t for t in run_profile(copy).tables}
    assert tables["product_category_name_translation"].header_ok
    assert run_profile(copy).checks["category_without_translation"] == 4


def test_markdown_lists_every_table_and_check(synthetic_dir):
    md = to_markdown(run_profile(synthetic_dir), "t")
    for name in list(TABLE_BY_NAME) + list(CHECKS):
        assert name in md


@pytest.mark.skipif(not REAL_OLIST.is_dir(), reason="real Olist files not downloaded")
def test_real_olist_known_numbers():
    """Numbers cross-checked independently (E1: Python csv; E4: dbt staging, exact decimals)."""
    profile = run_profile(REAL_OLIST)
    rows = {t.name: t.rows for t in profile.tables}
    assert rows["orders"] == 99_441
    assert profile.checks["review_id_reused"] == 789
    assert profile.checks["payment_mismatch"] == 303  # E1 said 380: float artefact


def _edit_first_item(copy: Path, column: str, value: str) -> None:
    f = copy / TABLE_BY_NAME["order_items"].filename
    with f.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    rows[0][column] = value
    with f.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_zero_price_is_not_counted_as_negative(tmp_path):
    generate(tmp_path, n_orders=50, seed=5, defects_per_type=0)
    _edit_first_item(tmp_path, "price", "0.00")
    assert run_profile(tmp_path).checks["negative_price"] == 0
    _edit_first_item(tmp_path, "price", "-0.01")
    assert run_profile(tmp_path).checks["negative_price"] == 1


def test_semicolon_file_is_reported_not_silently_parsed(tmp_path):
    generate(tmp_path, n_orders=50, seed=5, defects_per_type=0)
    f = tmp_path / TABLE_BY_NAME["sellers"].filename
    f.write_text(f.read_text(encoding="utf-8").replace(",", ";"), encoding="utf-8")
    profile = run_profile(tmp_path)
    tables = {t.name: t for t in profile.tables}
    assert not tables["sellers"].header_ok
    assert profile.checks["orphan_seller"] is None  # could not run: reported, not guessed
    assert profile.checks["orphan_product"] == 0  # unrelated checks still run
    assert "not run" in to_markdown(profile, "t")
