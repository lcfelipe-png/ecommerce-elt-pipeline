"""Load landing files into DuckDB ``raw.*`` tables, one (table, batch) at a time.

ELT: the raw layer keeps every value as text, exactly as received (an empty field becomes
NULL). Types, decimal commas and date formats are dealt with in dbt staging (step E3).

What the loader guarantees:

* **Robust reading**: UTF-8 (with or without BOM) or Latin-1; ``,`` or ``;`` separator.
* **Nothing disappears**: a row that cannot be read goes to ``raw._rejected`` with its row
  number, the raw text and a reason; ``rows_read = rows_loaded + rows_rejected`` is checked
  before the load is committed.
* **Idempotent**: loading the same (table, batch) again replaces it in one transaction. If the
  file is byte-identical to the last successful load it is skipped (``unchanged``).
* **Audit**: every attempt is written to ``audit.load_log``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from ecommerce_elt.sources.olist import TABLE_BY_NAME, TABLES, SourceTable

AUDIT_COLUMNS = (
    "_batch_id", "_load_id", "_source_file", "_file_sha256", "_row_number", "_loaded_at",
)  # fmt: skip


# ---- reading ----------------------------------------------------------------------------


@dataclass
class Rejected:
    row_number: int  # 1-based data row (the header is row 0)
    reason: str
    raw_line: str


@dataclass
class ParsedFile:
    sha256: str
    encoding: str
    delimiter: str
    header_ok: bool
    rows: list[tuple[int, list[str]]] = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)
    blank_lines: int = 0

    @property
    def rows_read(self) -> int:
        return len(self.rows) + len(self.rejected)


def _decode(data: bytes) -> tuple[str, str]:
    """UTF-8 first (BOM stripped); Latin-1 as a fallback, which can decode any byte."""
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def _delimiter(header_line: str) -> str:
    return ";" if header_line.count(";") > header_line.count(",") else ","


def parse_file(path: Path, table: SourceTable) -> ParsedFile:
    """Read and validate one landing file against the catalog columns of ``table``."""
    data = path.read_bytes()
    text, encoding = _decode(data)
    first_line = text.split("\n", 1)[0]
    delimiter = _delimiter(first_line)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = [h.strip() for h in next(reader, [])]
    parsed = ParsedFile(
        sha256=hashlib.sha256(data).hexdigest(),
        encoding=encoding,
        delimiter=delimiter,
        header_ok=tuple(header) == table.columns,
    )
    expected = len(table.columns)
    row_number = 0
    for fields in reader:
        if not fields:
            parsed.blank_lines += 1
            continue
        row_number += 1
        raw = delimiter.join(fields)
        if not parsed.header_ok:
            reason = f"header_mismatch: got {header}"
            parsed.rejected.append(Rejected(row_number, reason, raw))
        elif len(fields) != expected:
            reason = f"wrong_field_count: got {len(fields)}, expected {expected}"
            parsed.rejected.append(Rejected(row_number, reason, raw))
        else:
            parsed.rows.append((row_number, fields))
    return parsed


# ---- schema -----------------------------------------------------------------------------


def ensure_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Create the raw and audit schemas and tables if they do not exist."""
    con.execute("create schema if not exists raw")
    con.execute("create schema if not exists audit")
    for t in TABLES:
        cols = ", ".join(f'"{c}" varchar' for c in t.columns)
        con.execute(
            f"create table if not exists raw.{t.name} ({cols}, _batch_id varchar not null, "
            "_load_id varchar not null, _source_file varchar not null, "
            "_file_sha256 varchar not null, _row_number integer not null, "
            "_loaded_at timestamp not null)"
        )
    con.execute(
        "create table if not exists raw._rejected (table_name varchar not null, "
        "_batch_id varchar not null, _load_id varchar not null, _source_file varchar not null, "
        "_row_number integer not null, reason varchar not null, raw_line varchar, "
        "_loaded_at timestamp not null)"
    )
    con.execute(
        "create table if not exists audit.load_log (load_id varchar not null, "
        "batch_id varchar not null, table_name varchar not null, source_file varchar not null, "
        "file_sha256 varchar, encoding varchar, delimiter varchar, rows_read integer, "
        "rows_loaded integer, rows_rejected integer, rows_replaced integer, "
        "blank_lines integer, status varchar not null, message varchar, "
        "loaded_at timestamp not null)"
    )


# ---- loading ----------------------------------------------------------------------------


@dataclass
class LoadResult:
    load_id: str
    batch_id: str
    table: str
    status: str  # loaded | unchanged | failed
    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    rows_replaced: int = 0
    message: str | None = None


def _last_loaded_hash(con, table: str, batch_id: str) -> str | None:
    row = con.execute(
        "select file_sha256 from audit.load_log where table_name = ? and batch_id = ? "
        "and status = 'loaded' order by loaded_at desc limit 1",
        [table, batch_id],
    ).fetchone()
    return row[0] if row else None


def _log(con, r: LoadResult, path: Path, parsed: ParsedFile | None, now: datetime) -> None:
    con.execute(
        "insert into audit.load_log values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            r.load_id, r.batch_id, r.table, path.name,
            parsed.sha256 if parsed else None,
            parsed.encoding if parsed else None,
            parsed.delimiter if parsed else None,
            r.rows_read, r.rows_loaded, r.rows_rejected, r.rows_replaced,
            parsed.blank_lines if parsed else None,
            r.status, r.message, now,
        ],
    )  # fmt: skip


def _insert_rows(con, table: SourceTable, parsed: ParsedFile, meta: list) -> None:
    """Bulk insert through a temporary CSV (much faster than row-by-row inserts)."""
    if not parsed.rows:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".csv", newline="", encoding="utf-8",
                                     delete=False) as tmp:  # fmt: skip
        writer = csv.writer(tmp, lineterminator="\n")
        writer.writerow([*table.columns, "_row_number"])
        for row_number, fields in parsed.rows:
            writer.writerow([*fields, row_number])
    try:
        cols = ", ".join(f"'{c}': 'VARCHAR'" for c in table.columns)
        select_cols = ", ".join(f'"{c}"' for c in table.columns)
        con.execute(
            f"insert into raw.{table.name} select {select_cols}, ?, ?, ?, ?, "
            f"_row_number, ? from read_csv(?, header = true, delim = ',', quote = '\"', "
            f"escape = '\"', columns = {{{cols}, '_row_number': 'INTEGER'}})",
            [*meta, tmp.name],
        )
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def load_file(
    con: duckdb.DuckDBPyConnection,
    path: Path,
    table_name: str,
    batch_id: str,
    force: bool = False,
) -> LoadResult:
    """Load one landing file for (table, batch); replaces any previous load of that pair."""
    table = TABLE_BY_NAME[table_name]
    now = datetime.now(UTC).replace(tzinfo=None)
    result = LoadResult(uuid.uuid4().hex, batch_id, table_name, "failed")
    parsed = parse_file(path, table)
    result.rows_read = parsed.rows_read
    if not parsed.header_ok and parsed.rows_read == 0:
        result.message = "empty file or header only, with an unexpected header"
    elif parsed.encoding != "utf-8":
        result.message = "not valid UTF-8: whole file decoded as Latin-1, check accents"
    if not force and _last_loaded_hash(con, table_name, batch_id) == parsed.sha256:
        result.status = "unchanged"
        _log(con, result, path, parsed, now)
        return result

    meta = [batch_id, result.load_id, path.name, parsed.sha256, now]
    con.execute("begin transaction")
    try:
        result.rows_replaced = con.execute(
            f"delete from raw.{table_name} where _batch_id = ?", [batch_id]
        ).fetchone()[0]
        con.execute(
            "delete from raw._rejected where table_name = ? and _batch_id = ?",
            [table_name, batch_id],
        )
        _insert_rows(con, table, parsed, meta)
        if parsed.rejected:
            con.executemany(
                "insert into raw._rejected values (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    [table_name, batch_id, result.load_id, path.name, r.row_number, r.reason,
                     r.raw_line, now]
                    for r in parsed.rejected
                ],
            )  # fmt: skip
        result.rows_loaded = con.execute(
            f"select count(*) from raw.{table_name} where _load_id = ?", [result.load_id]
        ).fetchone()[0]
        result.rows_rejected = con.execute(
            "select count(*) from raw._rejected where _load_id = ?", [result.load_id]
        ).fetchone()[0]
        if result.rows_loaded + result.rows_rejected != result.rows_read:
            raise RuntimeError(
                f"count mismatch: read {result.rows_read}, loaded {result.rows_loaded}, "
                f"rejected {result.rows_rejected}"
            )
        result.status = "loaded"
        _log(con, result, path, parsed, now)
        con.execute("commit")
    except Exception as exc:
        con.execute("rollback")
        result.status, result.message = "failed", str(exc)
        result.rows_loaded = result.rows_rejected = result.rows_replaced = 0
        _log(con, result, path, parsed, now)
        raise
    return result


def load_batch(
    con: duckdb.DuckDBPyConnection, landing_dir: Path, batch_id: str, force: bool = False
) -> list[LoadResult]:
    """Load every table file present in one batch folder."""
    folder = landing_dir / batch_id
    if not folder.is_dir():
        raise FileNotFoundError(f"batch folder not found: {folder}")
    results = []
    for t in TABLES:
        path = folder / f"{t.name}.csv"
        if path.is_file():
            results.append(load_file(con, path, t.name, batch_id, force))
    return results
