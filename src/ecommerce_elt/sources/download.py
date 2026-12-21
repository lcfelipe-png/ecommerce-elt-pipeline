"""Get the Olist CSVs into ``data/raw/olist`` and verify their SHA-256.

Usage:
    python -m ecommerce_elt.sources.download                 # from Kaggle (needs credentials)
    python -m ecommerce_elt.sources.download --from-dir DIR  # copy an existing download
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from ecommerce_elt.settings import load_settings
from ecommerce_elt.sources.checksums import expected_checksums, verify_dir
from ecommerce_elt.sources.kaggle import collect_expected, download_dataset, prepare_credentials
from ecommerce_elt.sources.olist import FILENAMES, KAGGLE_DATASET


def acquire(out_dir: Path, from_dir: Path | None = None) -> None:
    """Copy from ``from_dir`` or download from Kaggle into ``out_dir``."""
    if from_dir is not None:
        collect_expected(from_dir, out_dir, FILENAMES)
        return
    prepare_credentials(os.environ)
    with tempfile.TemporaryDirectory() as tmp:
        folder = download_dataset(KAGGLE_DATASET, Path(tmp))
        collect_expected(folder, out_dir, FILENAMES)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Exit code 1 if any file is missing or differs from the checksum."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-dir", type=Path, help="folder with an existing Olist download")
    parser.add_argument("--out-dir", type=Path, help="default: $DATA_DIR/raw/olist")
    parser.add_argument("--verify-only", action="store_true", help="only check existing files")
    args = parser.parse_args(argv)

    out_dir = args.out_dir or load_settings().data_dir / "raw" / "olist"
    if not args.verify_only:
        acquire(out_dir, args.from_dir)

    results = verify_dir(out_dir, expected_checksums())
    for r in results:
        print(f"{r.status:9} {r.filename}")
    bad = [r for r in results if r.status != "ok"]
    print(f"{len(results) - len(bad)}/{len(results)} files verified in {out_dir}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
