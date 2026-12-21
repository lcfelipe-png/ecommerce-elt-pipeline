"""Olist catalog, checksum verification, Kaggle credentials and the download CLI."""

import json
from pathlib import Path

import pytest

from ecommerce_elt.sources import download
from ecommerce_elt.sources.checksums import (
    CHECKSUM_FILE,
    expected_checksums,
    file_sha256,
    verify_dir,
)
from ecommerce_elt.sources.kaggle import TOKEN_VAR, collect_expected, prepare_credentials
from ecommerce_elt.sources.olist import FILENAMES, TABLES

# ---- catalog -------------------------------------------------------------------------------


def test_catalog_has_the_9_olist_files_once():
    assert len(TABLES) == 9
    assert len(set(FILENAMES)) == 9


def test_keys_are_columns_of_their_table():
    for t in TABLES:
        assert set(t.key) <= set(t.columns), t.name


def test_checksum_list_covers_exactly_the_catalog():
    assert set(expected_checksums()) == set(FILENAMES)
    assert json.loads(CHECKSUM_FILE.read_text())["dataset"] == "olistbr/brazilian-ecommerce"


# ---- checksums -----------------------------------------------------------------------------


def _write(dir_: Path, files: dict[str, str]) -> dict[str, str]:
    dir_.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (dir_ / name).write_text(text, encoding="utf-8")
    return {name: file_sha256(dir_ / name) for name in files}


def test_verify_reports_ok_missing_and_mismatch(tmp_path):
    expected = _write(tmp_path, {"a.csv": "x\n1\n", "b.csv": "y\n2\n"})
    expected["c.csv"] = "0" * 64
    (tmp_path / "b.csv").write_text("y\n3\n")  # changed after the checksum was taken
    status = {r.filename: r.status for r in verify_dir(tmp_path, expected)}
    assert status == {"a.csv": "ok", "b.csv": "mismatch", "c.csv": "missing"}


def test_sha256_is_of_exact_bytes(tmp_path):
    (tmp_path / "crlf.csv").write_bytes(b"x\r\n1\r\n")
    (tmp_path / "lf.csv").write_bytes(b"x\n1\n")
    assert file_sha256(tmp_path / "crlf.csv") != file_sha256(tmp_path / "lf.csv")


# ---- download CLI --------------------------------------------------------------------------


@pytest.fixture
def fake_source(tmp_path, monkeypatch):
    src = tmp_path / "src" / "nested"
    expected = _write(src, {name: f"col\n{name}\n" for name in FILENAMES})
    monkeypatch.setattr(download, "expected_checksums", lambda: expected)
    return tmp_path / "src"


def test_from_dir_copies_and_verifies(fake_source, tmp_path, capsys):
    out = tmp_path / "out"
    assert download.main(["--from-dir", str(fake_source), "--out-dir", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(FILENAMES)
    assert "9/9 files verified" in capsys.readouterr().out


def test_tampered_file_fails_verification(fake_source, tmp_path):
    out = tmp_path / "out"
    download.main(["--from-dir", str(fake_source), "--out-dir", str(out)])
    (out / FILENAMES[0]).write_text("col\ntampered\n")
    assert download.main(["--verify-only", "--out-dir", str(out)]) == 1


def test_missing_source_file_raises(tmp_path):
    _write(tmp_path / "src", {FILENAMES[0]: "x\n"})
    with pytest.raises(RuntimeError, match="missing expected files"):
        download.main(["--from-dir", str(tmp_path / "src"), "--out-dir", str(tmp_path / "o")])


def test_kaggle_path_without_credentials_fails_before_download(tmp_path, monkeypatch):
    for var in (TOKEN_VAR, "KAGGLE_USERNAME", "KAGGLE_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(download, "download_dataset", lambda *a: pytest.fail("must not download"))
    with pytest.raises(RuntimeError, match="KAGGLE_API_TOKEN"):
        download.main(["--out-dir", str(tmp_path)])


def test_kaggle_path_uses_downloaded_folder(fake_source, tmp_path, monkeypatch):
    monkeypatch.setenv(TOKEN_VAR, "KGAT_test")
    monkeypatch.setattr(download, "download_dataset", lambda dataset, work: fake_source)
    assert download.main(["--out-dir", str(tmp_path / "out")]) == 0


# ---- Kaggle credentials (kept from the earlier pipe project) -------------------------------


def test_api_token_is_preferred():
    env = {TOKEN_VAR: "KGAT_abc", "KAGGLE_USERNAME": "me", "KAGGLE_KEY": "old"}
    assert prepare_credentials(env) == "api_token"


def test_new_token_in_kaggle_key_is_promoted_to_api_token():
    env = {"KAGGLE_USERNAME": "me", "KAGGLE_KEY": "KGAT_abc"}
    assert prepare_credentials(env) == "api_token"
    assert env[TOKEN_VAR] == "KGAT_abc"


def test_legacy_username_and_key():
    assert prepare_credentials({"KAGGLE_USERNAME": "me", "KAGGLE_KEY": "abc"}) == "legacy_key"


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"KAGGLE_USERNAME": "your-kaggle-username", "KAGGLE_KEY": "your-kaggle-api-key"},
        {TOKEN_VAR: "your-kaggle-api-token"},
        {"KAGGLE_KEY": "abc"},
    ],
)
def test_missing_or_placeholder_credentials_raise(env):
    with pytest.raises(RuntimeError, match="KAGGLE_API_TOKEN"):
        prepare_credentials(env)


def test_collect_expected_flattens_folders(tmp_path):
    src = tmp_path / "src"
    (src / "nested").mkdir(parents=True)
    (src / "nested" / "a.csv").write_text("x\n1\n")
    (src / "b.csv").write_text("y\n2\n")
    (src / "extra.txt").write_text("ignored")
    paths = collect_expected(src, tmp_path / "out", ["b.csv", "a.csv"])
    assert [p.name for p in paths] == ["a.csv", "b.csv"]
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["a.csv", "b.csv"]
