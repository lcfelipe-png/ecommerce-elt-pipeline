## Decision 018: Offline dashboard, short-lived connection and score stored with the warehouse
**Status:** approved (2026-12-23)

**Context:** decision 007 chose Streamlit + Plotly. During implementation, three points needed a choice: (1) a map by state needs state outlines or map tiles, both downloaded from the internet; (2) DuckDB lets a single process write, and a read connection open in another process already blocks the load; (3) the quality score came from `dbt/target`, which holds the last dbt run, possibly on another warehouse (the synthetic one used by tests): the Olist dashboard showed the synthetic score.

**Decision:**
1. A "map" without tiles: one dot per 3-digit zip region, at the coordinates already rounded in step E5b; the outline of Brazil comes from the data itself. Works offline.
2. The dashboard opens DuckDB read-only and only while a page renders; it closes it right after. A test keeps the dashboard open in one process and loads data in another.
3. The pipeline writes the dbt test results to `audit.dq_test_results`, in the same warehouse; the dashboard reads them from there.
4. The default period leaves out the sparse months at both ends (Olist starts with few orders in 2016 and ends with 1 order in Sep 2018): the longest run of months with at least 10% of the busiest month. The slider reaches every month and a caption says so.

**Alternatives:** (a) a choropleth by state with a downloaded GeoJSON: rejected, it depends on the internet and on a third-party file; (b) a cached connection (`st.cache_resource`): rejected, it blocks `make run` while the dashboard is open; (c) the whole period by default: rejected, the drop to 1 order in the last month looks like a sales collapse.

**Consequences:** each page reruns its queries on every interaction. The map is approximate on purpose (privacy).
