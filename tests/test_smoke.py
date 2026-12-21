"""E0 smoke tests: the package imports, settings resolve, and the dbt project is valid."""

from pathlib import Path

import pytest
from dbt.cli.main import dbtRunner

import ecommerce_elt
from ecommerce_elt.settings import PROJECT_ROOT, load_settings


def test_package_has_version():
    assert ecommerce_elt.__version__ == "0.1.0"


def test_settings_defaults_resolve_inside_project():
    s = load_settings(env={})
    assert s.duckdb_path == PROJECT_ROOT / "data" / "warehouse.duckdb"
    assert s.data_dir == PROJECT_ROOT / "data"
    assert (s.dbt_project_dir / "dbt_project.yml").is_file()


def test_settings_respect_env_and_absolute_paths(tmp_path: Path):
    s = load_settings(env={"DUCKDB_PATH": str(tmp_path / "x.duckdb"), "DATA_DIR": "other"})
    assert s.duckdb_path == tmp_path / "x.duckdb"
    assert s.data_dir == PROJECT_ROOT / "other"


@pytest.fixture
def dbt_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "smoke.duckdb"))
    return ["--project-dir", str(PROJECT_ROOT / "dbt"), "--profiles-dir", str(PROJECT_ROOT / "dbt")]


def test_dbt_project_parses(dbt_env, tmp_path):
    result = dbtRunner().invoke(["parse", *dbt_env, "--target-path", str(tmp_path / "target")])
    assert result.success, result.exception


def test_dbt_connects_to_duckdb(dbt_env):
    result = dbtRunner().invoke(["debug", *dbt_env])
    assert result.success, result.exception
