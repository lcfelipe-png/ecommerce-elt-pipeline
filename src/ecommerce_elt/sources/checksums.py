"""SHA-256 verification of source files against the committed checksum list."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

CHECKSUM_FILE = Path(__file__).with_name("olist_sha256.json")


def file_sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of the file bytes."""
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def expected_checksums(checksum_file: Path = CHECKSUM_FILE) -> dict[str, str]:
    """Read the expected {filename: sha256} map."""
    return json.loads(checksum_file.read_text(encoding="utf-8"))["files"]


@dataclass(frozen=True)
class FileCheck:
    filename: str
    status: str  # "ok" | "missing" | "mismatch"
    actual: str | None = None


def verify_dir(directory: Path, expected: dict[str, str]) -> list[FileCheck]:
    """Check every expected file in ``directory``; never raises for a bad file."""
    results = []
    for name, digest in sorted(expected.items()):
        path = directory / name
        if not path.is_file():
            results.append(FileCheck(name, "missing"))
            continue
        actual = file_sha256(path)
        results.append(FileCheck(name, "ok" if actual == digest else "mismatch", actual))
    return results
