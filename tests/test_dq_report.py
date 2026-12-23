"""dq_report (decision 013): scores computed by hand on a small artifact set, a failing test
lowers the score, the HTML is self-contained and never carries compiled SQL or secrets."""

import json
from pathlib import Path

import duckdb
import pytest

from ecommerce_elt import dq_report, pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import generate


def _test_node(name, parents, severity="ERROR", attached=None):
    return {
        "unique_id": f"test.p.{name}", "resource_type": "test", "name": name,
        "attached_node": attached, "config": {"severity": severity},
        "depends_on": {"nodes": parents},
    }  # fmt: skip


def _artifacts(statuses: dict[str, str]):
    """Tables a (model), b (model), raw.c (source), d (model, untested); tests:
    a: t1 error, t2 error, t3 warn | b: t4 error | raw.c: t5 error | a+b: t6 error (cross)."""
    nodes = {
        "model.p.a": {"resource_type": "model", "name": "a", "config": {"enabled": True}},
        "model.p.b": {"resource_type": "model", "name": "b", "config": {"enabled": True}},
        "model.p.d": {"resource_type": "model", "name": "d", "config": {"enabled": True}},
        "model.p.off": {"resource_type": "model", "name": "off", "config": {"enabled": False}},
    }
    tests = [
        _test_node("t1", ["model.p.a"], attached="model.p.a"),
        _test_node("t2", ["model.p.a"], attached="model.p.a"),
        _test_node("t3", ["model.p.a"], severity="warn", attached="model.p.a"),
        _test_node("t4", ["model.p.b"]),  # singular test on one table: no attached_node
        _test_node("t5", ["source.p.raw.c"], attached="source.p.raw.c"),
        _test_node("t6", ["model.p.a", "model.p.b"]),
    ]
    nodes.update({t["unique_id"]: t for t in tests})
    manifest = {
        "metadata": {"project_name": "demo"},
        "nodes": nodes,
        "sources": {"source.p.raw.c": {"resource_type": "source", "source_name": "raw",
                                       "name": "c", "config": {"enabled": True}}},
    }  # fmt: skip
    results = [
        {"unique_id": f"test.p.{t}", "status": s, "failures": 0 if s == "pass" else 2,
         "message": None if s == "pass" else "Got 2 results", "compiled_code": "SELECT 'CODE'"}
        for t, s in statuses.items()
    ]  # fmt: skip
    results.append({"unique_id": "model.p.a", "status": "success", "message": "OK"})
    run_results = {"metadata": {"dbt_version": "1.12.8"}, "args": {"which": "build"},
                   "results": results}  # fmt: skip
    return manifest, run_results


ALL_PASS = {f"t{i}": "pass" for i in range(1, 7)}


def _scores(report) -> dict[str, float | None]:
    return {t.name: t.score for t in report.tables}


def test_scores_match_a_hand_calculation():
    statuses = {**ALL_PASS, "t3": "warn", "t4": "fail", "t6": "error"}
    report = dq_report.build_report(*_artifacts(statuses), env={})
    # a: t1+t2 pass (3+3), t3 warn (weight 1, no credit) -> 6/7
    # b: t4 fail -> 0/3 | raw.c: 3/3 | d: no tests | cross: t6 error -> 0/3
    assert _scores(report) == {
        "a": 85.7, "b": 0.0, "raw.c": 100.0, "d": None, "cross-table checks": 0.0,
    }  # fmt: skip
    # overall: passed 3+3+3 = 9 of 3+3+1+3+3+3 = 16
    assert report.score == 56.2
    assert "off" not in _scores(report)  # disabled models are not tables


def test_all_passing_is_100_and_one_failure_lowers_it():
    assert dq_report.build_report(*_artifacts(ALL_PASS), env={}).score == 100.0
    failing = dq_report.build_report(*_artifacts({**ALL_PASS, "t5": "fail"}), env={})
    assert failing.score == 81.2  # 13 of 16
    warned = dq_report.build_report(*_artifacts({**ALL_PASS, "t3": "warn"}), env={})
    assert failing.score < warned.score < 100  # an error test weighs more than a warning


def test_skipped_test_gets_no_credit():
    report = dq_report.build_report(*_artifacts({**ALL_PASS, "t1": "skipped"}), env={})
    assert _scores(report)["a"] == 57.1  # 4 of 7


def test_no_tests_means_no_score():
    manifest, run_results = _artifacts({})
    assert dq_report.build_report(manifest, run_results, env={}).score is None


def test_html_is_self_contained_escaped_and_without_code_or_secrets():
    manifest, run_results = _artifacts({**ALL_PASS, "t4": "fail", "t5": "fail"})
    manifest["nodes"]["test.p.t4"]["name"] = "<script>alert(1)</script>"
    leaked = "Database error near 'my-secret-salt-123' " + "x" * 900
    run_results["results"][3]["message"] = leaked
    env = {"PII_SALT": "my-secret-salt-123", "HOME": "/root"}
    report = dq_report.build_report(manifest, run_results, env=env)
    page = dq_report.render_html(report)
    assert "<script" not in page and "&lt;script&gt;" in page
    assert "http://" not in page and "https://" not in page and "<link" not in page
    assert "my-secret-salt-123" not in page and "[redacted]" in page
    assert "Got 2 results" in page  # t5: short message shown...
    assert "CODE" not in page  # ...but compiled SQL never copied
    assert "[...]" in page  # long messages are cut


def test_model_that_did_not_build_is_listed():
    manifest, run_results = _artifacts(ALL_PASS)
    run_results["results"].append(
        {"unique_id": "model.p.b", "status": "error", "message": "Parser Error"}
    )
    report = dq_report.build_report(manifest, run_results, env={})
    assert report.build_problems == [("b", "error", "Parser Error")]
    assert "Nodes that did not build (1)" in dq_report.render_html(report)


def test_warehouse_sections_are_optional(tmp_path):
    manifest, run_results = _artifacts(ALL_PASS)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "run_results.json").write_text(json.dumps(run_results))
    duckdb.connect(str(tmp_path / "empty.duckdb")).close()
    report = dq_report.write_report(tmp_path, tmp_path / "r.html", tmp_path / "empty.duckdb")
    assert report.sections == []  # another project: no reconciliation table, no section
    assert (tmp_path / "r.html").read_text().startswith("<!DOCTYPE html>")


# ---- on this project's real dbt artifacts ---------------------------------------------------


def test_pipeline_writes_report_from_real_artifacts(tmp_path, monkeypatch):
    salt = "integration-salt-0123456789"
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("PII_SALT", salt)
    s = load_settings()
    generate(s.source_dir, n_orders=60, seed=71, defects_per_type=1)
    pipeline.main(["run"])
    page = (tmp_path / "reports" / "dq_report.html").read_text(encoding="utf-8")
    target = PROJECT_ROOT / "dbt" / "target"
    assert salt in (target / "run_results.json").read_text()  # the salt is in the artifacts...
    assert salt not in page  # ...but not in the report
    manifest = json.loads((target / "manifest.json").read_text())
    results = json.loads((target / "run_results.json").read_text())["results"]
    weights = [
        (3 if manifest["nodes"][r["unique_id"]]["config"]["severity"].lower() == "error" else 1,
         r["status"] == "pass")
        for r in results if r["unique_id"].startswith("test.")
    ]  # fmt: skip
    expected = round(100 * sum(w for w, ok in weights if ok) / sum(w for w, _ in weights), 1)
    assert f">{expected:.1f}<" in page
    assert "Reconciliation" in page and "Quarantine and warnings by rule" in page


@pytest.mark.parametrize("missing", ["manifest.json", "run_results.json"])
def test_missing_artifact_is_a_clear_error(tmp_path, missing):
    manifest, run_results = _artifacts(ALL_PASS)
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "run_results.json").write_text(json.dumps(run_results))
    (tmp_path / missing).unlink()
    with pytest.raises(FileNotFoundError, match=missing):
        dq_report.write_report(tmp_path, tmp_path / "r.html")
    assert not Path(tmp_path / "r.html").exists()


def test_report_is_written_even_when_the_build_fails(tmp_path, monkeypatch):
    calls = []

    class FailingRunner:
        def invoke(self, args):
            return type("Result", (), {"success": False})()

    monkeypatch.setattr("dbt.cli.main.dbtRunner", FailingRunner)
    monkeypatch.setattr(dq_report, "write_report", lambda *a, **kw: calls.append(a) or
                        dq_report.Report("p", "", "", "", [], [], []))  # fmt: skip
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit, match="dbt build failed"):
        pipeline.cmd_dbt_build(load_settings())
    assert len(calls) == 1
