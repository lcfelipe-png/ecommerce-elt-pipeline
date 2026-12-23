## Decision 004: Quarantine by blocking rule, instead of only failing a test
**Status:** approved (2026-12-21)

**Context:** a failing dbt test stops the whole pipeline because of 3 rows; a test that only warns leaves a bad row in the report.

**Decision:** a blocking rule takes the row out of the mart and writes it to `quarantine.*` with a `rule_id` and a reason; a non-blocking rule becomes a counted *warn*; dbt tests ensure the clean mart follows the rules.

**Alternatives:** dbt `store_failures`: rejected as the main mechanism, it keeps failures for analysis but does not take the row out of the mart and has no standard reason (it can still be used as support).

**Consequences:** each rule lives in one place (a macro) and is used both to filter and to quarantine.
