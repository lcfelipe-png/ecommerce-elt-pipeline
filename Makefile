# Load .env when present so dbt and Python see the same paths.
ifneq (,$(wildcard .env))
include .env
export
endif

# dbt resolves relative paths from the current folder, so hand it an absolute path.
DUCKDB_PATH ?= data/warehouse.duckdb
export DBT_DUCKDB_PATH := $(abspath $(DUCKDB_PATH))

DBT = uv run dbt --no-use-colors
DBT_DIRS = --project-dir dbt --profiles-dir dbt

.PHONY: setup test lint fmt dbt-debug dbt-parse dbt-build run clean

setup:            ## Install locked dependencies into .venv
	uv sync --frozen

test:             ## Python tests
	uv run pytest

lint:             ## Python + SQL lint
	uv run ruff check .
	uv run ruff format --check .
	uv run sqlfluff lint dbt/models dbt/tests dbt/macros

fmt:
	uv run ruff format .
	uv run ruff check --fix .

dbt-debug:
	$(DBT) debug $(DBT_DIRS)

dbt-parse:
	$(DBT) parse $(DBT_DIRS)

dbt-build:
	$(DBT) build $(DBT_DIRS)

run: dbt-build    ## Full pipeline (grows step by step: load -> dbt build -> dashboard)

clean:
	$(DBT) clean $(DBT_DIRS)
	rm -f data/*.duckdb data/*.duckdb.wal
