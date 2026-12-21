# E-commerce ELT Pipeline with Auditable Data Quality

> **Status: work in progress (step E0 of 8).** Sections marked *TBD* are filled as each step is delivered.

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
| `make dbt-debug` | checks dbt can reach DuckDB |
| `make dbt-build` | runs dbt models and tests |

## Results

*TBD (measured on the real Olist dataset in step E8).*

## Design decisions

See [docs/decisions/](docs/decisions/).

## Data

Brazilian E-Commerce Public Dataset by Olist (license and attribution confirmed in step E1).
Tests and CI use a synthetic dataset with the same schema.
