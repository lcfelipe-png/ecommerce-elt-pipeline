## Decision 008: No Data Vault 2.0 layer in this project
**Status:** approved (2026-12-21)

**Context:** the author knows Data Vault 2.0 well, but most freelance ELT jobs ask for dbt with a star schema; Data Vault would add at least one step to the scope.

**Decision:** staging → intermediate → marts (star schema), with no raw vault.

**Alternatives:** a raw vault (hubs, links, satellites) between staging and marts: rejected here, more time and harder to explain to a client in 30 seconds; kept as the differentiator of a later portfolio project (migration).

**Consequences:** this project stays focused on quality and reconciliation; Data Vault shows up later in the portfolio.
