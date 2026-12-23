## Decision 009: Power BI as an optional extra, outside "run in 3 commands"
**Status:** superseded by 019 (2026-12-23)

**Context:** BI clients ask for Power BI, but it does not run in Docker/Linux.

**Decision:** the official dashboard is Streamlit (decision 007); after step E8, an optional `.pbix` reads the marts exported to Parquet.

**Alternatives:** Power BI as the only dashboard: rejected, it breaks reproducibility.

**Consequences:** an export-to-Parquet step is needed; the `.pbix` is built by the author on Windows, from a prepared script.
