## Decision 003: dbt-core 1.x (Python) instead of dbt v2 (Fusion engine)
**Status:** approved (2026-12-21)

**Context:** dbt v2 (Rust engine, with DuckDB built in) is recent; the open-source Core 2.0 was in alpha in June 2026.

**Decision:** dbt-core 1.x + dbt-duckdb, which installs with pip alongside the rest of the Python stack and is what most clients use today.

**Alternatives:** dbt v2: rejected for now, compatibility of packages such as `dbt_expectations` not verified; kept as a future improvement (the project can be checked with `dbt parse --use-v2-parser`).

**Consequences:** revisit this decision when the open-source v2 leaves pre-release.
