"""Data quality report for any dbt project, from its artifacts only (decision 013).

Reads ``manifest.json`` and ``run_results.json`` (written by every dbt run, on any database)
and writes one static HTML file: a 0-100 score per table, the tests that failed or warned,
and models that did not build. No network, no JavaScript, no compiled SQL.

Score of a table = 100 x (weight of its passed tests) / (weight of all its tests), with
weight 3 for severity ``error`` and 1 for ``warn``: a broken key hurts more than a warning.
A test counts as passed only with status ``pass``; ``fail``, ``warn``, ``error`` and
``skipped`` give no credit. A test that depends on one table scores that table; a test over
several tables (e.g. a reconciliation) goes to "cross-table checks". Tables without tests
get no score and are listed as such.

Optionally, ``--warehouse`` adds sections read from a DuckDB file (here: reconciliation and
quarantine by rule); a section whose table does not exist is left out, so the report still
works on any project.

    python -m ecommerce_elt.dq_report --target dbt/target --out data/reports/dq_report.html
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

SEVERITY_WEIGHT = {"error": 3, "warn": 1}
TABLE_TYPES = ("model", "source", "seed", "snapshot")
CROSS_TABLE = "cross-table checks"
MAX_MESSAGE = 500
SECRET_NAME = re.compile(r"SALT|SECRET|TOKEN|PASSWORD|KEY", re.IGNORECASE)

# Optional sections read from the warehouse: (title, relation that must exist, query).
WAREHOUSE_SECTIONS = (
    (
        "Reconciliation (rows read = rejected + quarantined + published)",
        ("audit", "reconciliation"),
        "select entity, count(*) as batches, sum(rows_read) as rows_read, "
        "sum(rows_rejected) as rejected, sum(rows_quarantined) as quarantined, "
        "sum(rows_published) as published, "
        "count(*) filter (where status != 'ok') as batches_not_closing "
        "from audit.reconciliation group by entity order by entity",
    ),
    (
        "Quarantine and warnings by rule (rows hit)",
        ("quarantine", "quality_rule_results"),
        "select rule_id, entity, severity, description, rows_hit "
        "from quarantine.quality_rule_results where rows_hit > 0 "
        "order by rows_hit desc, rule_id",
    ),
)


@dataclass
class TestResult:
    unique_id: str
    name: str
    table: str
    severity: str
    status: str
    failures: int | None
    message: str

    @property
    def weight(self) -> int:
        return SEVERITY_WEIGHT.get(self.severity, SEVERITY_WEIGHT["error"])

    @property
    def passed(self) -> bool:
        return self.status == "pass"


@dataclass
class TableScore:
    name: str
    resource_type: str
    tests: list[TestResult] = field(default_factory=list)

    @property
    def score(self) -> float | None:
        return score(self.tests)

    def count(self, status: str) -> int:
        return sum(t.status == status for t in self.tests)


@dataclass
class Report:
    project: str
    dbt_version: str
    generated_at: str
    command: str
    tables: list[TableScore]
    tests: list[TestResult]
    build_problems: list[tuple[str, str, str]]  # (node, status, message)
    sections: list[tuple[str, list[str], list[tuple]]] = field(default_factory=list)

    @property
    def score(self) -> float | None:
        return score(self.tests)


def score(tests: list[TestResult]) -> float | None:
    """Weighted share of passed tests, 0-100; None when there is nothing to score."""
    total = sum(t.weight for t in tests)
    if total == 0:
        return None
    return round(100 * sum(t.weight for t in tests if t.passed) / total, 1)


def redact(text: str | None, env: dict[str, str] | None = None) -> str:
    """Hide secret env values (names with SALT, SECRET, TOKEN, PASSWORD, KEY) and cap length."""
    env = os.environ if env is None else env
    text = text or ""
    for name, value in env.items():
        if SECRET_NAME.search(name) and len(value) >= 8:
            text = text.replace(value, "[redacted]")
    return text if len(text) <= MAX_MESSAGE else text[:MAX_MESSAGE] + " [...]"


def _display_name(node: dict) -> str:
    if node.get("resource_type") == "source":
        return f"{node.get('source_name')}.{node.get('name')}"
    return node.get("name", node.get("unique_id", "?"))


def build_report(manifest: dict, run_results: dict, env: dict[str, str] | None = None) -> Report:
    nodes = {**manifest.get("nodes", {}), **manifest.get("sources", {})}
    tables = {
        uid: TableScore(_display_name(n), n["resource_type"])
        for uid, n in nodes.items()
        if n.get("resource_type") in TABLE_TYPES and n.get("config", {}).get("enabled", True)
    }
    cross = TableScore(CROSS_TABLE, "")
    tests: list[TestResult] = []
    problems: list[tuple[str, str, str]] = []
    for r in run_results.get("results", []):
        uid = r["unique_id"]
        node = nodes.get(uid, {})
        if node.get("resource_type") == "test" or uid.startswith("test."):
            parents = [p for p in node.get("depends_on", {}).get("nodes", []) if p in tables]
            owner_id = node.get("attached_node") or (parents[0] if len(parents) == 1 else None)
            owner = tables.get(owner_id, cross) if owner_id else cross
            severity = str(node.get("config", {}).get("severity", "error")).lower()
            t = TestResult(
                unique_id=uid,
                name=node.get("name", uid),
                table=owner.name,
                severity=severity,
                status=r.get("status", "unknown"),
                failures=r.get("failures"),
                message=redact(r.get("message"), env),
            )
            owner.tests.append(t)
            tests.append(t)
        elif r.get("status") in ("error", "skipped", "fail"):
            problems.append((_display_name(node) if node else uid, r["status"],
                             redact(r.get("message"), env)))  # fmt: skip
    ordered = sorted(tables.values(), key=lambda t: (t.score is None, t.score or 0, t.name))
    if cross.tests:
        ordered.append(cross)
    meta = run_results.get("metadata", {})
    return Report(
        project=manifest.get("metadata", {}).get("project_name") or "dbt project",
        dbt_version=meta.get("dbt_version", ""),
        generated_at=meta.get("generated_at", ""),
        command=str(run_results.get("args", {}).get("which", "")),
        tables=ordered,
        tests=tests,
        build_problems=problems,
    )


def add_warehouse_sections(report: Report, warehouse: Path) -> None:
    import duckdb

    try:
        con = duckdb.connect(str(warehouse), read_only=True)
    except duckdb.ConnectionException:
        # dbt-duckdb in this same process still holds the file open read-write
        con = duckdb.connect(str(warehouse))
    with con:
        existing = set(
            con.execute("select table_schema, table_name from information_schema.tables")
            .fetchall()
        )  # fmt: skip
        for title, relation, sql in WAREHOUSE_SECTIONS:
            if relation in existing:
                cur = con.execute(sql)
                report.sections.append((title, [d[0] for d in cur.description], cur.fetchall()))


# ---- HTML ----------------------------------------------------------------------------------

CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:2rem auto;
max-width:1100px;padding:0 1rem;color:#1f2328;background:#fff}
h1{margin-bottom:.2rem}h2{margin-top:2.2rem;border-bottom:1px solid #d0d7de;padding-bottom:.3rem}
.meta{color:#59636e;font-size:.9rem}
.score{font-size:3rem;font-weight:700}
table{border-collapse:collapse;width:100%;font-size:.9rem;margin-top:.5rem}
th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid #eaeef2;vertical-align:top}
th{background:#f6f8fa}td.n{text-align:right;font-variant-numeric:tabular-nums}
.bar{background:#eaeef2;border-radius:3px;height:.7rem;width:120px;display:inline-block}
.bar span{display:block;height:100%;border-radius:3px}
.good{background:#1a7f37}.mid{background:#bf8700}.bad{background:#cf222e}
.tag{font-size:.75rem;padding:.05rem .4rem;border-radius:3px;background:#eaeef2}
.fail,.error{color:#cf222e;font-weight:600}.warn,.skipped{color:#9a6700;font-weight:600}
code{font-size:.8rem;word-break:break-all}
"""


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _bar(value: float | None) -> str:
    if value is None:
        return '<span class="tag">not tested</span>'
    css = "good" if value >= 95 else "mid" if value >= 80 else "bad"
    return (f'<span class="bar"><span class="{css}" style="width:{value:.0f}%"></span></span> '
            f"{value:.1f}")  # fmt: skip


def _grid(headers: list[str], rows: list[tuple], numeric: set[int] = frozenset()) -> str:
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(
            f'<td class="n">{_e(v)}</td>' if i in numeric else f"<td>{v}</td>"
            for i, v in enumerate(row)
        ) + "</tr>"
        for row in rows
    )  # fmt: skip
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render_html(report: Report) -> str:
    total = report.score
    tested = [t for t in report.tables if t.tests]
    untested = [t for t in report.tables if not t.tests]
    problems = [t for t in report.tests if not t.passed]
    parts = [
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>",
        f"<title>Data quality: {_e(report.project)}</title><style>{CSS}</style></head><body>",
        f"<h1>Data quality report: {_e(report.project)}</h1>",
        f"<p class='meta'>dbt {_e(report.dbt_version)} · command: {_e(report.command)} · "
        f"run at {_e(report.generated_at)} · {len(report.tests)} tests on {len(tested)} tables "
        "· weights: error = 3, warn = 1</p>",
        f"<div class='score'>{'n/a' if total is None else f'{total:.1f}'}"
        "<span class='meta'> / 100</span></div>",
    ]
    if report.build_problems:
        parts.append(f"<h2>Nodes that did not build ({len(report.build_problems)})</h2>")
        parts.append(_grid(["Node", "Status", "Message"], [
            (_e(n), f"<span class='{_e(s)}'>{_e(s)}</span>", f"<code>{_e(m)}</code>")
            for n, s, m in report.build_problems
        ]))  # fmt: skip
    parts.append(f"<h2>Tests not passing ({len(problems)})</h2>")
    if problems:
        parts.append(_grid(["Table", "Test", "Severity", "Status", "Rows", "Message"], [
            (_e(t.table), f"<code>{_e(t.name)}</code>", _e(t.severity),
             f"<span class='{_e(t.status)}'>{_e(t.status)}</span>", _e(t.failures),
             f"<code>{_e(t.message)}</code>")
            for t in sorted(problems, key=lambda t: (-t.weight, t.table, t.name))
        ], numeric={4}))  # fmt: skip
    else:
        parts.append("<p>Every test passed.</p>")
    parts.append("<h2>Score by table</h2>")
    parts.append(_grid(["Table", "Type", "Tests", "Pass", "Warn", "Fail/error", "Score"], [
        (_e(t.name), _e(t.resource_type), len(t.tests), t.count("pass"), t.count("warn"),
         t.count("fail") + t.count("error") + t.count("skipped"), _bar(t.score))
        for t in tested
    ], numeric={2, 3, 4, 5}))  # fmt: skip
    if untested:
        parts.append(f"<h2>Tables without tests ({len(untested)})</h2><p>")
        parts.append(", ".join(f"<code>{_e(t.name)}</code>" for t in untested) + "</p>")
    for title, headers, rows in report.sections:
        numbers = (
            {i for i, v in enumerate(rows[0]) if isinstance(v, int | float | Decimal)}
            if rows
            else set()
        )
        parts.append(f"<h2>{_e(title)}</h2>")
        parts.append(_grid(headers, [
            tuple(f"{v:,}" if i in numbers and v is not None else _e(v) for i, v in enumerate(r))
            for r in rows
        ], numeric=numbers))  # fmt: skip
    parts.append("</body></html>")
    return "\n".join(parts)


def save_to_duckdb(report: Report, warehouse: Path) -> None:
    """Keep the test results with the data they were run on (audit.dq_test_results), so a
    dashboard reading this warehouse never shows the score of another run."""
    import duckdb

    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema if not exists audit")
        con.execute(
            "create or replace table audit.dq_test_results (run_at varchar, table_name varchar, "
            "test_name varchar, severity varchar, status varchar, failures bigint, "
            "message varchar)"
        )
        con.executemany(
            "insert into audit.dq_test_results values (?, ?, ?, ?, ?, ?, ?)",
            [(report.generated_at, t.table, t.name, t.severity, t.status, t.failures, t.message)
             for t in report.tests],
        )  # fmt: skip


def write_report(
    target: Path, out: Path, warehouse: Path | None = None, save_results: bool = False
) -> Report:
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    run_results = json.loads((target / "run_results.json").read_text(encoding="utf-8"))
    report = build_report(manifest, run_results)
    if warehouse is not None and warehouse.exists():
        add_warehouse_sections(report, warehouse)
        if save_results:
            save_to_duckdb(report, warehouse)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(report), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--target", type=Path, default=Path("dbt/target"),
                   help="dbt target folder with manifest.json and run_results.json")  # fmt: skip
    p.add_argument("--out", type=Path, default=Path("data/reports/dq_report.html"))
    p.add_argument("--warehouse", type=Path, help="optional DuckDB file for extra sections")
    args = p.parse_args(argv)
    report = write_report(args.target, args.out, args.warehouse)
    total = "n/a" if report.score is None else f"{report.score:.1f}"
    print(f"data quality score {total}/100 ({len(report.tests)} tests) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
