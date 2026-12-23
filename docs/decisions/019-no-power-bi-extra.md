## Decision 019: No Power BI extra
**Status:** approved (2026-12-23) · supersedes 009

**Context:** decision 009 planned an optional `.pbix` after step E8. With the project finished, the author decided not to build it.

**Decision:** the Streamlit dashboard (decisions 007 and 018) is the only dashboard; no export to Parquet and no `.pbix`.

**Alternatives:** build the `.pbix` as planned in 009: rejected by the author; it would add a manual Windows-only step outside "run in 3 commands".

**Consequences:** less to maintain; the marts can still be read by any BI tool that reads DuckDB or Parquet, if a client asks.
