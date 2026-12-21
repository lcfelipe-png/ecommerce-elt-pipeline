## Decisão 002: DuckDB como warehouse local
**Status:** aprovada (2026-12-21)

**Contexto:** "run in 3 commands" sem servidor e sem conta em nuvem.

**Decisão:** DuckDB em arquivo, acessado pelo dbt (dbt-duckdb) e pelo Streamlit.

**Alternativas:** PostgreSQL — descartado: container extra e menos adequado a análise; Databricks/Snowflake — descartado: custo e conta para quem clona.

**Consequências:** sem concorrência de escrita (ok para batch); migração para nuvem = trocar o adapter, documentado no README.
