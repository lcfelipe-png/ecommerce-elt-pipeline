# E-commerce ELT Pipeline with Auditable Data Quality

From raw CSV files to a star schema and a dashboard, where **every source row is accounted
for**: it reaches the reports, or it sits in quarantine with a reason, or it was rejected at
load with the raw text kept. The build fails if a single row or a single cent goes missing.
Built on the public Olist e-commerce dataset (1.55M rows) with Python, DuckDB, dbt and
Streamlit.

**Highlights**

- **Reconciliation that fails the build:** per table and daily batch, rows read = rejected +
  quarantined + published, and money in = money out. On Olist: 1,550,922 rows, 0 differences.
- **42 quality rules in one catalog** (29 block, 13 warn), with quarantine that cascades from
  an order to its items, payments and reviews. Synthetic data with 13 injected defect types
  and a ground-truth file proves each rule catches exactly what it should.
- **Incremental by daily batch** and idempotent: reloading a day replaces it; tests prove
  that loading in steps gives exactly the same facts as a full rebuild.
- **PII masking driven by YAML** (`meta: {pii: hash | truncate | round | drop}`), with a
  salted hash and tests proving no original id, zip code or review text reaches the marts.
- **Generic data quality report**: a 0-100 score per table from dbt's own artifacts, usable
  on any dbt project.
- **158 Python tests + 113 dbt tests**, deliberately broken code checked against them at
  every step (mutation testing by hand), CI in about 2 minutes.

![Sales dashboard](docs/img/dashboard-sales.png)

## Business problem

A marketplace needs a single trusted source for revenue, delivery performance and customer
satisfaction, and must be able to prove that every source row is either in the reports or in
quarantine with a reason.

## Architecture

```mermaid
flowchart LR
    A[CSV files<br/>Olist or synthetic] --> B[Python split + load<br/>daily batches, idempotent]
    B --> C[(DuckDB raw<br/>text as received)]
    B --> J[raw._rejected<br/>audit.load_log]
    C --> D[dbt staging<br/>types, BR formats]
    D --> E[dbt intermediate<br/>42 quality rules]
    E --> Q[quarantine<br/>row + reasons]
    E --> F[dbt marts<br/>star schema, PII masked]
    F --> M[metrics]
    J --> R[audit.reconciliation<br/>read = rejected + quarantined + published]
    Q --> R
    F --> R
    F --> S[Streamlit dashboard]
    R --> S
    R --> H[HTML quality report]
```

Model-level lineage of one fact, generated from the dbt manifest: [docs/lineage.md](docs/lineage.md).

## Run in 3 commands

Requires [uv](https://docs.astral.sh/uv/) and `make` (or only Docker, see below).

```bash
cp .env.example .env
make setup
make run
```

By default this runs on generated synthetic data, so no download or account is needed.
`make setup` also writes a random `PII_SALT` to `.env`. Then `make dashboard` opens the
dashboard at http://localhost:8501, and `data/reports/dq_report.html` has the quality report.
To run on the real Olist dataset: `make data-olist`, then set `DATA_SOURCE=olist` in `.env`.

Or with Docker (runs the same pipeline steps as `make run`):

```bash
docker build -t ecommerce-elt . && docker run --rm ecommerce-elt
```

## Development

| Command | What it does |
|---|---|
| `make test` | Python tests (pytest) |
| `make lint` | ruff + sqlfluff |
| `make split` | splits the source into daily batches under `data/landing/<source>/<batch>/` |
| `make load` | loads every batch into DuckDB `raw.*` (re-running is safe: unchanged files are skipped, changed ones replace their batch) |
| `make data-olist` | gets the 9 Olist CSVs into `data/raw/olist` (Kaggle, or `OLIST_FROM_DIR=...`) and checks their SHA-256 |
| `make data-synthetic` | writes Olist-shaped synthetic data with injected defects and `ground_truth.csv` |
| `make profile` | raw data profile of Olist → [docs/profiling/olist_raw_profile.md](docs/profiling/olist_raw_profile.md) |
| `make dbt-debug` | checks dbt can reach DuckDB |
| `make dbt-build` | runs dbt models and tests |
| `make dq-report` | HTML quality report from the last dbt run |
| `make dashboard` | Streamlit dashboard (read-only) on the warehouse |

CI runs lint, five groups of tests and the end-to-end pipeline as parallel jobs; a check
fails CI if a test file is missing from the groups.

## How loading works

* **Batches**: orders go to the day they were placed; items, payments and reviews follow their
  order; reference tables (products, sellers, geolocation, translation) go to a `reference`
  batch; anything that cannot be placed goes to `unassigned`. The split is reconciled per table.
* **Raw = text, as received**: every column is loaded as text (types are handled in dbt), with
  `_batch_id`, `_load_id`, `_source_file`, `_file_sha256`, `_row_number` and `_loaded_at`.
* **Nothing disappears**: unreadable rows go to `raw._rejected` with a reason and the raw text;
  each load checks `rows read = rows loaded + rows rejected` before committing.
* **Audit**: every load attempt (loaded, unchanged or failed) is in `audit.load_log`.

On the real Olist data: 1,550,922 rows in 635 batches, 0 rows rejected, and the raw tables
match the source files value for value (timings in Results).

## Staging (dbt)

`staging.stg_*` (one view per source table) types every column and standardizes text:

* decimals accept `12.50`, `12,50` and `1.234,56`; timestamps accept ISO and `dd/mm/yyyy`;
* cities lower-case without accents (`São Paulo` → `sao paulo`), states upper-case, zip
  prefixes left-padded to 5 digits; Olist's misspelled `*_lenght` columns renamed;
* any value that is present but cannot be read is listed in `_parse_errors` (never silently
  turned into NULL), and lineage columns (`_batch_id`, `_row_number`, ...) are kept;
* a test checks that every staging view has exactly as many rows as its raw table.

Tests: null keys stop the build; duplicates, unknown codes, orphans and parse errors are
warnings, handled by quarantine rules in the next step. On real Olist every value parses,
and the only warning is the 13 products whose category has no English translation.

## Quality rules and quarantine

All rules live in one place, [`dbt/macros/quality_rules.sql`](dbt/macros/quality_rules.sql)
(id, entity, severity, description, SQL condition), and are published as
`quarantine.quality_rules` with hit counts in `quarantine.quality_rule_results`.

* **block**: the row leaves the clean flow (`intermediate.int_*`) and goes to
  `quarantine.quarantine_<entity>` with `rule_ids` and readable `reasons`
  (a row failing 2 rules is 1 quarantine row with 2 reasons).
* **warn**: the row stays, flagged in `_warn_rules`.
* **cascade**: an order with a quarantined item is quarantined, and its items, payments and
  reviews follow it, so no partial order reaches the reports.
* **nothing disappears**: a test fails the build unless, for every entity,
  `staging rows = clean rows + quarantined rows`; and the clean models must pass strict
  key and relationship tests.

On synthetic data, every injected defect is caught by its rule, with exact counts (including
the cascade). On real Olist nothing needs to be blocked; the warnings are:

| Rule | Rows |
|---|---:|
| `REV_ID_SHARED`: the same review id on more than one order | 1,603 |
| `ORD_WITHOUT_ITEMS`: order with no items | 775 |
| `PRD_NO_CATEGORY`: product without category | 610 |
| `ORD_PAYMENT_MISMATCH`: payments differ from items + freight by more than 0.01 | 303 |
| `PRD_CATEGORY_UNTRANSLATED`: category without English translation | 13 |
| `ORD_DELIVERED_WITHOUT_DATE`: "delivered" without delivery date | 8 |
| `ORD_WITHOUT_PAYMENT`: order with no payment | 1 |

## Marts (star schema)

| Table | Grain |
|---|---|
| `marts.fct_orders` | one order: items, value, payment, delivery days, on-time flag, review score |
| `marts.fct_order_items` | one item of an order |
| `marts.fct_payments` | one payment line of an order |
| `marts.dim_customer` | one person (hashed `customer_unique_id`), location from the latest order |
| `marts.dim_product`, `dim_seller`, `dim_date` | product (category in English when translated), seller, calendar |
| `marts.metrics_monthly` | KPIs per month and customer state |
| `marts.metrics_category_monthly` | revenue per month and category |

Metric definitions are in [decision 016](docs/decisions/016-estrela-metricas-e-incremental-por-lote.md):
a sale is any order not canceled or unavailable; revenue is items + freight; "on time" compares
the delivery date with the estimated date.

Facts are **incremental by daily batch**: a batch whose files were (re)loaded is deleted and
rebuilt whole; untouched batches are left alone; a change in reference data triggers a full
refresh. Tests prove that loading the batches in three steps gives exactly the same facts as a
full rebuild, including after a batch is reloaded with an order that moved to quarantine.
A test also recomputes every monthly KPI in plain Python from the source CSVs.

## Reconciliation

`audit.reconciliation` has one row per source table and daily batch, and the build fails
unless all three accounts close:

| Account | Rule |
|---|---|
| Load | rows read from the file − rows rejected = rows in the raw layer |
| Rows | rows read = rejected + quarantined + published |
| Money | staging amount = quarantined amount + published amount (items, payments) |

"Published" means the fact table for order data, and the clean model for reference data
(`published_in` says which). Tests delete one row from a fact, one row from the quarantine
and one row from raw, and take one cent off a price: each one fails the build.

## Dashboard

```bash
make dashboard        # http://localhost:8501, after make run
```

Two pages, read-only on the warehouse:

- **Sales:** valid sales, revenue, average ticket, on-time delivery, delivery days and
  review score, with month and state filters; revenue and sales per month; customers by
  3-digit zip region; revenue by state; top categories.
- **Data health:** quality score of the dbt tests of the run that built this warehouse,
  reconciliation by table and by daily batch, rows hit by each quality rule, tests not
  passing.

![Sales page](docs/img/dashboard-sales.png)

![Data health page](docs/img/dashboard-health.png)

Every number comes from `src/ecommerce_elt/dashboard/queries.py`, and tests check each one
against the dbt metrics or a direct query on the marts. It works offline: the "map" is
the customers' own (rounded) coordinates, with no map tiles. The app opens the DuckDB file
only while a page renders, so `make run` can reload data while the dashboard is open.
With Docker: `docker run --rm -p 8501:8501 ecommerce-elt sh -c "uv run --no-sync python -m
ecommerce_elt.pipeline run && uv run --no-sync streamlit run
src/ecommerce_elt/dashboard/app.py --server.address 0.0.0.0"`.

## Data quality report

Every `make run` ends with `data/reports/dq_report.html`, a single static page (no internet,
no JavaScript) built by `src/ecommerce_elt/dq_report.py` from dbt's own artifacts
(`manifest.json`, `run_results.json`), so **it works on any dbt project, on any database**:

```bash
python -m ecommerce_elt.dq_report --target path/to/dbt/target --out report.html
```

- Score per table, 0 to 100: passed tests weighted by severity (error = 3, warn = 1).
  `fail`, `warn`, `error` and `skipped` get no credit; tests over several tables go to
  "cross-table checks"; tables without tests are listed, not scored.
- Tests not passing, with their row counts, and nodes that did not build.
- With `--warehouse`, extra sections when the tables exist: here, reconciliation and
  quarantine by rule.
- The report never copies compiled SQL, and hides the value of any environment variable
  whose name contains SALT, SECRET, TOKEN, PASSWORD or KEY.
- It is written even when the build fails, which is when it is most needed.
- `make run` always writes a report that matches its warehouse. `make dq-report` alone reads
  whatever dbt ran last, which may have been on another warehouse: check the run time in
  the report header.

## Personal data (PII)

Olist already anonymized its data (ids are hashes, zip codes keep 5 of 8 digits, no names or
e-mails). The masking here shows the technique and protects what is still sensitive: the
stable person id, the zip code, coordinates and the free text of reviews.

Raw and staging keep data as received (so every mart row traces back to its source); **the
marts only expose masked values**. The policy lives in YAML, not in SQL:

```yaml
- name: customer_unique_id
  config: {meta: {pii: hash}}                    # salted SHA-256 (PII_SALT in .env)
- name: zip_code_prefix
  config: {meta: {pii: truncate, pii_length: 3}} # region, not street
- name: latitude
  config: {meta: {pii: round, pii_digits: 2}}    # ~1 km
- name: review_comment_message
  config: {meta: {pii: drop}}                    # kept only as has_comment / length
```

A model ends with `{{ pii_select('final') }}` and the macro in `dbt/macros/pii.sql` applies
whatever its YAML says, so the same file works on another project. A `pii_policy` test checks
every built table against its own policy, and `not_in_relation` checks that no original id
appears in a masked column. `make setup` writes a random `PII_SALT` to `.env`; with
`DATA_SOURCE=olist`, dbt refuses to start without one. Python tests check that no original id,
zip code or review text appears anywhere in the marts. dbt writes compiled SQL (with the salt)
to `dbt/target` and `dbt/logs`, which are git-ignored: never publish them.

## Results

Measured on the real Olist dataset, on a 4-core VM:

| | |
|---|---:|
| From scratch: split + load + dbt build | 142 s (load 79 s, dbt build 29 s) |
| Run again with no new data | 85 s (3,155 files checked and skipped, dbt 27 s) |
| Rows read / rejected / quarantined / published | 1,550,922 / 0 / 0 / 1,550,922 (9 tables × 635 batches) |
| dbt | 44 models, 113 tests: 112 pass, 1 warning → quality score 99.6 / 100 |
| Warnings kept in the data | 7 rules, 3,313 rows (largest: 1,603 reviews sharing an id) |
| Valid sales / customers | 98,207 orders from 96,096 customers |
| Revenue (items + freight) | R$ 15,735,527 · average ticket R$ 160.23 |
| Delivery | 93.2% on time · 12.5 days on average |
| Average review score | 4.12 |

Rows per layer (Olist):

| Layer | Rows |
|---|---:|
| raw (9 tables) | 1,550,922 |
| staging | 1,550,922 |
| clean intermediate (7 tables) | 550,688 |
| quarantine | 0 |
| marts: `fct_orders` / `fct_order_items` / `fct_payments` | 99,441 / 112,650 / 103,886 |
| marts: `dim_customer` / `dim_product` / `dim_seller` | 96,096 / 32,951 / 3,095 |

On the default synthetic data (500 orders, 39 injected defects) the quarantine holds 12
orders, 27 items, 13 payments and 18 reviews, each with its reasons, and the reconciliation
still closes for every batch.

## Design decisions

18 decision records in [docs/decisions/](docs/decisions/) (in Portuguese): context, decision,
alternatives and consequences, including the ones replaced along the way. Examples: why
DuckDB and dbt-core instead of a server database, why raw is text only, why reconciliation
fails the build, why no Data Vault in this project.

## Data

**Source:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
(about 100k orders, 2016 to 2018, 9 CSV files). License: CC BY-NC-SA 4.0, as stated on the
Kaggle page. The CSVs are not stored in this repository; `make data-olist` fetches them and
verifies each file against the SHA-256 list in `src/ecommerce_elt/sources/olist_sha256.json`.

**What the raw data looks like** (full report in [docs/profiling](docs/profiling/olist_raw_profile.md)):
1.55M rows in 9 files. All keys are unique and every foreign key resolves, but there are real
issues to handle downstream: 303 orders whose payments differ from items + freight by more than 0.01, 775 orders
with no items, 8 "delivered" orders with no delivery date, 789 review ids reused across orders,
610 products with no category, 13 products whose category has no English translation, and
261,831 fully duplicated geolocation rows.

**Synthetic data:** tests and CI use a generator with the same schema that injects 13 defect
types and writes a `ground_truth.csv`, so the quality checks can be scored exactly.
