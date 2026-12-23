## Decision 002: DuckDB as the local warehouse
**Status:** approved (2026-12-21)

**Context:** "run in 3 commands" with no server and no cloud account.

**Decision:** a DuckDB file, used by dbt (dbt-duckdb) and by Streamlit.

**Alternatives:** PostgreSQL: rejected, one more container and less suited to analytics; Databricks/Snowflake: rejected, cost and an account for anyone who clones the repo.

**Consequences:** no concurrent writes (fine for batch); moving to the cloud means switching the dbt adapter, documented in the README.
