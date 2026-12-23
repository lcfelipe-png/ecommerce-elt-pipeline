## Decision 013: Generic quality report from dbt artifacts
**Status:** approved (2026-12-21, plan addendum 1; implemented in step E6b)

**Context:** the author's earlier project planned a "sellable" `dq_report`, reusable with other clients.

**Decision:** read only `manifest.json` and `run_results.json`, which every dbt project writes on any database, and produce a static HTML page with a 0-100 score per table (passed tests, weighted by severity), failed tests, quarantined rows and reconciliation. The report does not copy compiled SQL (which may contain the salt from decision 012).

**Alternatives:** (a) Elementary (dbt observability package): rejected, it depends on the dbt Hub, creates tables in the client's database and is heavy for a portfolio; (b) Great Expectations: rejected, a second test engine duplicating the dbt tests.

**Consequences:** the report only sees what dbt tests; the score depends on tests having well-chosen severities.
