## Decision 007: Streamlit for the dashboard
**Status:** approved (2026-12-21)

**Context:** the dashboard must run in Docker, on the same data, with no license.

**Decision:** Streamlit + Plotly, read-only on DuckDB.

**Alternatives:** Power BI: rejected as the main deliverable, it runs neither in Docker/Linux nor in "run in 3 commands" (see decision 009); Evidence.dev: rejected, it adds Node.js to the project just for this; Metabase: rejected, its configuration lives in its own database and is hard to version.

**Consequences:** a Python dashboard, versioned in the repo; it looks less "corporate BI" than Power BI.
