"""Kaggle credentials check and dataset download (official ``kagglehub`` client)."""

from __future__ import annotations

import shutil
from collections.abc import Iterable, MutableMapping
from pathlib import Path

TOKEN_VAR = "KAGGLE_API_TOKEN"
NEW_TOKEN_PREFIX = "KGAT_"


def _is_set(value: str | None) -> bool:
    """True for a non-empty value that is not an .env.example placeholder."""
    return bool(value) and not str(value).startswith("your-")


def prepare_credentials(env: MutableMapping[str, str]) -> str:
    """Validate Kaggle credentials in ``env`` and return which kind is used."""
    if _is_set(env.get(TOKEN_VAR)):
        return "api_token"
    key = env.get("KAGGLE_KEY", "")
    if _is_set(key) and key.startswith(NEW_TOKEN_PREFIX):
        env[TOKEN_VAR] = key  # new-style token pasted into KAGGLE_KEY
        return "api_token"
    if _is_set(env.get("KAGGLE_USERNAME")) and _is_set(key):
        return "legacy_key"
    raise RuntimeError(
        "Set KAGGLE_API_TOKEN (or KAGGLE_USERNAME and KAGGLE_KEY) in .env (see .env.example)."
    )


def download_dataset(dataset: str, work_dir: Path) -> Path:
    """Download and unpack ``dataset`` into ``work_dir``; return the folder."""
    import kagglehub  # optional dependency: `uv sync --extra kaggle`

    work_dir.mkdir(parents=True, exist_ok=True)
    return Path(kagglehub.dataset_download(dataset, output_dir=str(work_dir), force_download=True))


def collect_expected(src_dir: Path, out_dir: Path, expected: Iterable[str]) -> list[Path]:
    """Copy the expected files (found anywhere under ``src_dir``) flat into ``out_dir``."""
    found = {p.name: p for p in src_dir.rglob("*") if p.is_file()}
    expected = sorted(expected)
    missing = [name for name in expected if name not in found]
    if missing:
        raise RuntimeError(f"Source is missing expected files: {missing}")
    out_dir.mkdir(parents=True, exist_ok=True)
    return [Path(shutil.copy2(found[name], out_dir / name)) for name in expected]
