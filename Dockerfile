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

# Same entry point as `make run`.
# Dashboard: docker run -p 8501:8501 <image> sh -c "uv run --no-sync python -m ecommerce_elt.pipeline run && uv run --no-sync streamlit run src/ecommerce_elt/dashboard/app.py --server.address 0.0.0.0"
EXPOSE 8501
CMD ["uv", "run", "--no-sync", "python", "-m", "ecommerce_elt.pipeline", "run"]
