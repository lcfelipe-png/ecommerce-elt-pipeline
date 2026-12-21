# E-commerce ELT Pipeline with Auditable Data Quality

> **Status: work in progress (step E1 of 8).** Sections marked *TBD* are filled as each step is delivered.

## Business problem

A marketplace needs a single trusted source for revenue, delivery performance and customer
satisfaction, and must be able to prove that every source row is either in the reports or in
quarantine with a reason.

## Architecture

```mermaid
flowchart LR
    A[Olist CSVs] --> B[Python extract/load<br/>daily batches, audit log]
    B --> C[(DuckDB raw)]
    C --> D[dbt staging]
    D --> E[dbt intermediate<br/>business rules]
    E --> F[dbt marts<br/>star schema]
    E --> Q[quarantine<br/>row + reason]
    F --> R[reconciliation<br/>in = marts + quarantine + rejected]
    Q --> R
    F --> S[Streamlit dashboard]
    R --> S
```

## Run in 3 commands

Requires [uv](https://docs.astral.sh/uv/) and `make` (or only Docker, see below).

```bash
cp .env.example .env
make setup
make run
```

Or with Docker (runs the same pipeline steps as `make run`):

```bash
docker build -t ecommerce-elt . && docker run --rm ecommerce-elt
```

## Development

| Command | What it does |
|---|---|
| `make test` | Python tests (pytest) |
| `make lint` | ruff + sqlfluff |
| `make data-olist` | gets the 9 Olist CSVs into `data/raw/olist` (Kaggle, or `OLIST_FROM_DIR=...`) and checks their SHA-256 |
| `make data-synthetic` | writes Olist-shaped synthetic data with injected defects and `ground_truth.csv` |
| `make profile` | raw data profile of Olist → [docs/profiling/olist_raw_profile.md](docs/profiling/olist_raw_profile.md) |
| `make dbt-debug` | checks dbt can reach DuckDB |
| `make dbt-build` | runs dbt models and tests |

## Results

*TBD (measured on the real Olist dataset in step E8).*

## Design decisions

See [docs/decisions/](docs/decisions/).

## Data

**Source:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
(about 100k orders, 2016 to 2018, 9 CSV files). License: CC BY-NC-SA 4.0, as stated on the
Kaggle page. The CSVs are not stored in this repository; `make data-olist` fetches them and
verifies each file against the SHA-256 list in `src/ecommerce_elt/sources/olist_sha256.json`.

**What the raw data looks like** (full report in [docs/profiling](docs/profiling/olist_raw_profile.md)):
1.55M rows in 9 files. All keys are unique and every foreign key resolves, but there are real
issues to handle downstream: 380 orders whose payments do not match items + freight, 775 orders
with no items, 8 "delivered" orders with no delivery date, 789 review ids reused across orders,
610 products with no category, 13 products whose category has no English translation, and
261,831 fully duplicated geolocation rows.

**Synthetic data:** tests and CI use a generator with the same schema that injects 13 defect
types and writes a `ground_truth.csv`, so the quality checks can be scored exactly.
