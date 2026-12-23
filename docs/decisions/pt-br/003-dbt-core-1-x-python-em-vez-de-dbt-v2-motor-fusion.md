## Decisão 003: dbt-core 1.x (Python) em vez de dbt v2 (motor Fusion)
**Status:** aprovada (2026-12-21)

**Contexto:** o dbt v2 (motor em Rust, com DuckDB embutido) é recente; o Core 2.0 open source estava em alpha em jun/2026.

**Decisão:** dbt-core 1.x + dbt-duckdb, que instala via pip junto do resto do Python e é o que a maioria dos clientes usa hoje.

**Alternativas:** dbt v2 — descartado por ora: compatibilidade de pacotes como `dbt_expectations` não verificada; fica como melhoria futura (o projeto pode ser checado com `dbt parse --use-v2-parser`).

**Consequências:** revisar a decisão quando o v2 open source sair de pré-lançamento.
