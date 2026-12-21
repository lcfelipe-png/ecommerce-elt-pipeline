"""Runtime settings read from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    duckdb_path: Path
    data_dir: Path
    dbt_project_dir: Path


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_settings(env: dict[str, str] | None = None) -> Settings:
    """Build settings from ``env`` (defaults to ``os.environ``).

    Relative paths are resolved against the project root, so commands behave the same
    whatever the current directory is.
    """
    env = os.environ if env is None else env
    return Settings(
        duckdb_path=_resolve(env.get("DUCKDB_PATH", "data/warehouse.duckdb")),
        data_dir=_resolve(env.get("DATA_DIR", "data")),
        dbt_project_dir=PROJECT_ROOT / "dbt",
    )
