# Decision records

Each record states its context, the decision, the alternatives rejected and the
consequences. A decision is never rewritten: when it changes, the old record is marked
"superseded by NNN" and a new one is created. The records were written in Portuguese while
the project was built; the originals are kept in [pt-br/](pt-br/) (only status lines are updated there), and the files
here are their English translations. Decision 019 was written in English.

| # | Decision | Status |
|---|---|---|
| 001 | [Olist as the main source, synthetic data for tests](001-olist-as-main-source-synthetic-for-tests.md) | approved |
| 002 | [DuckDB as the local warehouse](002-duckdb-as-local-warehouse.md) | approved |
| 003 | [dbt-core 1.x instead of dbt v2 (Fusion)](003-dbt-core-1x-instead-of-dbt-v2-fusion.md) | approved |
| 004 | [Quarantine by blocking rule](004-quarantine-by-blocking-rule-instead-of-failing-test.md) | approved |
| 005 | [Simulated daily batches, idempotent load](005-simulated-daily-batches-idempotent-load.md) | approved |
| 006 | [Reconciliation as a test that fails the build](006-reconciliation-as-a-test-that-fails-the-build.md) | superseded by 017 |
| 007 | [Streamlit for the dashboard](007-streamlit-for-the-dashboard.md) | approved |
| 008 | [No Data Vault in this project](008-no-data-vault-in-this-project.md) | approved |
| 009 | [Power BI as an optional extra](009-power-bi-as-optional-extra.md) | superseded by 019 |
| 010 | [Versioned SHA-256 checksums](010-versioned-sha256-checksums-instead-of-signed-receipt.md) | approved |
| 011 | [Raw layer is text only, types in dbt](011-raw-layer-is-text-only-types-in-dbt.md) | approved |
| 012 | [PII masking in the marts](012-pii-masking-in-the-marts.md) | approved |
| 013 | [Generic quality report from dbt artifacts](013-generic-quality-report-from-dbt-artifacts.md) | approved |
| 014 | [Own generic tests instead of dbt_expectations](014-own-generic-tests-instead-of-dbt-expectations.md) | approved |
| 015 | [Single rule catalog and quarantine cascade](015-single-rule-catalog-and-quarantine-cascade.md) | approved |
| 016 | [Star schema, metrics, incremental by batch](016-star-schema-metrics-and-batch-incremental.md) | approved |
| 017 | [Reconciliation: three accounts and "published"](017-reconciliation-three-accounts-and-published.md) | approved |
| 018 | [Offline dashboard, short-lived connection](018-offline-dashboard-short-connection.md) | approved |
| 019 | [No Power BI extra](019-no-power-bi-extra.md) | approved |
