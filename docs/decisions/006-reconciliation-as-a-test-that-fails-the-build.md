## Decision 006: Reconciliation as a test that fails the build
**Status:** superseded by 017 (2026-12-22)

**Context:** traceability: nothing disappears without a record.

**Decision:** `audit.reconciliation` per batch and entity, with the account rows read = marts + quarantine + rejected at load; a difference ≠ 0 fails `dbt build`.

**Alternatives:** an informative count on the dashboard only: rejected, it does not stop a wrong number from being published.

**Consequences:** every new rule or filter has to enter the account.
