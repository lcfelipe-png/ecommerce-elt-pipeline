"""Lineage diagram: parents and children of a model, from a small hand-made manifest."""

import pytest

from ecommerce_elt.lineage import lineage, to_mermaid


def _node(name, schema, parents=(), kind="model"):
    return {"resource_type": kind, "name": name, "schema": schema, "source_name": "raw",
            "depends_on": {"nodes": list(parents)}}  # fmt: skip


MANIFEST = {
    "sources": {"source.p.raw.o": _node("o", "raw", kind="source")},
    "nodes": {
        "model.p.stg": _node("stg", "staging", ["source.p.raw.o"]),
        "model.p.fct": _node("fct", "marts", ["model.p.stg"]),
        "model.p.metric": _node("metric", "marts", ["model.p.fct"]),
        "model.p.other": _node("other", "marts", ["model.p.stg"]),  # sibling: left out
        "test.p.t": {**_node("t", "x", ["model.p.fct"]), "resource_type": "test"},
    },
}


def test_keeps_ancestors_and_descendants_only():
    nodes, edges = lineage(MANIFEST, "fct")
    assert {n["name"] for n in nodes.values()} == {"o", "stg", "fct", "metric"}
    assert edges == {("source.p.raw.o", "model.p.stg"), ("model.p.stg", "model.p.fct"),
                     ("model.p.fct", "model.p.metric")}  # fmt: skip
    text = to_mermaid(nodes, edges, "fct")
    assert text.index("subgraph raw") < text.index("subgraph staging") < text.index("marts")
    assert "[raw.o]" in text and "other" not in text


def test_unknown_model_is_an_error():
    with pytest.raises(SystemExit, match="nope"):
        lineage(MANIFEST, "nope")
