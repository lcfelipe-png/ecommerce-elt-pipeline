"""Pipeline CLI: split the source into daily batches, load them, run dbt.

Usage:
    python -m ecommerce_elt.pipeline split                 # source -> landing/<batch>/
    python -m ecommerce_elt.pipeline load [--batch B ...] [--force]
    python -m ecommerce_elt.pipeline ingest                # split + load every batch
    python -m ecommerce_elt.pipeline run                   # ingest + dbt build

The source is chosen by DATA_SOURCE (synthetic | olist) in .env.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter

import duckdb

from ecommerce_elt import batching, dq_report, loader
from ecommerce_elt.settings import Settings, load_settings
from ecommerce_elt.sources.olist import FILENAMES
from ecommerce_elt.synthetic import generate


def ensure_source(s: Settings) -> None:
    """Synthetic data is generated on first use; Olist must be fetched with make data-olist."""
    if all((s.source_dir / f).is_file() for f in FILENAMES):
        return
    if s.data_source == "synthetic":
        generate(s.source_dir)
        print(f"generated synthetic source in {s.source_dir}")
        return
    raise SystemExit(f"Olist files not found in {s.source_dir}: run `make data-olist` first.")


def cmd_split(s: Settings) -> None:
    ensure_source(s)
    manifest = batching.split_dataset(s.source_dir, s.landing_dir)
    counts = batching.reconcile(s.source_dir, s.landing_dir)
    bad = {t: c for t, c in counts.items() if c[0] != c[1]}
    if bad:
        raise SystemExit(f"split does not reconcile (source, batched): {bad}")
    print(f"split {sum(manifest.source_counts.values()):,} rows into "
          f"{len(manifest.batches)} batches in {s.landing_dir}; reconciled per table")  # fmt: skip


def cmd_load(s: Settings, batches: list[str] | None, force: bool) -> bool:
    """Load batches; return True when the reference batch was (re)loaded."""
    s.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    status: Counter = Counter()
    rows = Counter()
    reference_changed = False
    with duckdb.connect(str(s.duckdb_path)) as con:
        loader.ensure_schema(con)
        for batch in batches or batching.list_batches(s.landing_dir):
            for r in loader.load_batch(con, s.landing_dir, batch, force):
                status[r.status] += 1
                reference_changed |= batch == batching.REFERENCE_BATCH and r.status == "loaded"
                rows.update(read=r.rows_read, loaded=r.rows_loaded, rejected=r.rows_rejected)
    print(f"files: {dict(status)} | rows read {rows['read']:,}, loaded {rows['loaded']:,}, "
          f"rejected {rows['rejected']:,} | {time.perf_counter() - started:.1f}s")  # fmt: skip
    return reference_changed


def cmd_dbt_build(s: Settings, full_refresh: bool = False) -> None:
    """dbt build; --full-refresh when reference data changed (facts are incremental by day)."""
    import os

    from dbt.cli.main import dbtRunner

    os.environ["DBT_DUCKDB_PATH"] = str(s.duckdb_path)
    d = str(s.dbt_project_dir)
    args = ["build", "--project-dir", d, "--profiles-dir", d]
    if full_refresh:
        args.append("--full-refresh")
        print("reference data changed: dbt build --full-refresh")
    ok = dbtRunner().invoke(args).success
    # the report is written even when the build fails: that is when it is most useful
    out = s.data_dir / "reports" / "dq_report.html"
    report = dq_report.write_report(
        s.dbt_project_dir / "target", out, s.duckdb_path, save_results=True
    )
    total = "n/a" if report.score is None else f"{report.score:.1f}"
    print(f"data quality score {total}/100 ({len(report.tests)} tests): {out}")
    if not ok:
        raise SystemExit("dbt build failed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("split")
    p_load = sub.add_parser("load")
    p_load.add_argument("--batch", action="append", help="batch id; repeat for several")
    p_load.add_argument("--force", action="store_true", help="reload unchanged files too")
    sub.add_parser("ingest")
    p_run = sub.add_parser("run")
    p_run.add_argument("--full-refresh", action="store_true", help="rebuild every fact table")
    args = parser.parse_args(argv)
    s = load_settings()
    if args.cmd == "split":
        cmd_split(s)
    elif args.cmd == "load":
        cmd_load(s, args.batch, args.force)
    elif args.cmd in ("ingest", "run"):
        cmd_split(s)
        reference_changed = cmd_load(s, None, False)
        if args.cmd == "run":
            cmd_dbt_build(s, full_refresh=reference_changed or args.full_refresh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
