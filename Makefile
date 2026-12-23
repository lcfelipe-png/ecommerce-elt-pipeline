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

.PHONY: setup test lint fmt split load ingest data-olist data-synthetic profile dbt-debug dbt-parse dbt-build dq-report dashboard run clean

setup:            ## Install locked dependencies into .venv; create .env with a random PII_SALT
	uv sync --frozen
	uv run python -m ecommerce_elt.envfile

test:             ## Python tests
	uv run pytest

lint:             ## Python + SQL lint
	uv run ruff check .
	uv run ruff format --check .
	uv run sqlfluff lint dbt/models dbt/tests dbt/macros

fmt:
	uv run ruff format .
	uv run ruff check --fix .

data-olist:       ## Get Olist CSVs into data/raw/olist (Kaggle, or OLIST_FROM_DIR=...) + SHA-256 check
ifdef OLIST_FROM_DIR
	uv run python -m ecommerce_elt.sources.download --from-dir "$(OLIST_FROM_DIR)"
else
	uv run --extra kaggle python -m ecommerce_elt.sources.download
endif

data-synthetic:   ## Synthetic Olist-shaped data with injected defects + ground_truth.csv
	uv run python -m ecommerce_elt.synthetic --out-dir data/raw/synthetic

profile:          ## Raw data profile of the real Olist files -> docs/profiling/
	uv run python -m ecommerce_elt.sources.download --verify-only
	uv run python -m ecommerce_elt.profiling --source-dir data/raw/olist \
		--out docs/profiling/olist_raw_profile.md

dbt-debug:
	$(DBT) debug $(DBT_DIRS)

dbt-parse:
	$(DBT) parse $(DBT_DIRS)

dbt-build:
	$(DBT) build $(DBT_DIRS)

dashboard:        ## Streamlit dashboard on the warehouse (read-only) at http://localhost:8501
	uv run streamlit run src/ecommerce_elt/dashboard/app.py --browser.gatherUsageStats false

dq-report:        ## HTML data quality report from the last dbt run -> data/reports/dq_report.html
	uv run python -m ecommerce_elt.dq_report --target dbt/target --warehouse $(DUCKDB_PATH)

split:            ## Source CSVs -> data/landing/<source>/<batch>/ (daily batches)
	uv run python -m ecommerce_elt.pipeline split

load:             ## Load every landing batch into DuckDB raw.* (idempotent)
	uv run python -m ecommerce_elt.pipeline load

ingest:           ## split + load
	uv run python -m ecommerce_elt.pipeline ingest

run:              ## Full pipeline: split -> load -> dbt build (dashboard added in E7)
	uv run python -m ecommerce_elt.pipeline run

clean:
	$(DBT) clean $(DBT_DIRS)
	rm -f data/*.duckdb data/*.duckdb.wal
