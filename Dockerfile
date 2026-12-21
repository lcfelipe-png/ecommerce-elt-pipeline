FROM python:3.12-slim

RUN pip install --no-cache-dir "uv>=0.11,<0.12"

WORKDIR /app
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    DUCKDB_PATH=/app/data/warehouse.duckdb \
    DBT_DUCKDB_PATH=/app/data/warehouse.duckdb

COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

# Same steps as `make run` (the image has no `make`; keep both in sync until the
# pipeline CLI replaces them in step E2).
CMD ["uv", "run", "--no-sync", "dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"]
