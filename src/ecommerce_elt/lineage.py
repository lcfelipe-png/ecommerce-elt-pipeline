"""Mermaid lineage of one dbt model, from manifest.json (all its parents and children).

    python -m ecommerce_elt.lineage fct_orders > docs/lineage_fct_orders.mmd

Nodes are grouped by schema (raw, staging, intermediate, quarantine, marts, audit), so the
README shows the real dbt graph of one fact, readable, instead of the whole 50-node DAG.
"""

from __future__ import annotations

import json
import sys

from ecommerce_elt.settings import PROJECT_ROOT

KINDS = ("model", "source")


def _name(node: dict) -> str:
    if node["resource_type"] == "source":
        return f"{node['source_name']}.{node['name']}"
    return node["name"]


def lineage(manifest: dict, model: str) -> tuple[dict[str, dict], set[tuple[str, str]]]:
    nodes = {
        uid: n
        for uid, n in {**manifest["nodes"], **manifest["sources"]}.items()
        if n["resource_type"] in KINDS
    }
    parents = {uid: [p for p in n.get("depends_on", {}).get("nodes", []) if p in nodes]
               for uid, n in nodes.items()}  # fmt: skip
    children: dict[str, list[str]] = {uid: [] for uid in nodes}
    for uid, ps in parents.items():
        for p in ps:
            children[p].append(uid)
    start = next((u for u, n in nodes.items() if n["name"] == model and
                  n["resource_type"] == "model"), None)  # fmt: skip
    if start is None:
        raise SystemExit(f"model {model!r} not in manifest")
    keep, edges = {start}, set()
    for links, upstream in ((parents, True), (children, False)):
        todo = [start]
        while todo:
            uid = todo.pop()
            for other in links[uid]:
                edges.add((other, uid) if upstream else (uid, other))
                if other not in keep:
                    keep.add(other)
                    todo.append(other)
    return {u: nodes[u] for u in keep}, edges


def to_mermaid(nodes: dict[str, dict], edges: set[tuple[str, str]], focus: str) -> str:
    ids = {uid: f"n{i}" for i, uid in enumerate(sorted(nodes))}
    by_schema: dict[str, list[str]] = {}
    for uid, n in nodes.items():
        by_schema.setdefault(n.get("schema") or "other", []).append(uid)
    order = ["raw", "staging", "intermediate", "quarantine", "marts", "audit"]
    lines = ["flowchart LR"]
    for schema in sorted(by_schema, key=lambda s: order.index(s) if s in order else 99):
        lines.append(f"    subgraph {schema}")
        for uid in sorted(by_schema[schema], key=lambda u: _name(nodes[u])):
            lines.append(f"        {ids[uid]}[{_name(nodes[uid])}]")
        lines.append("    end")
    lines += [f"    {ids[a]} --> {ids[b]}" for a, b in sorted(edges)]
    focus_id = next(ids[u] for u, n in nodes.items() if n["name"] == focus)
    lines.append(f"    style {focus_id} stroke-width:3px")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    model = args[0] if args else "fct_orders"
    manifest = json.loads((PROJECT_ROOT / "dbt" / "target" / "manifest.json").read_text())
    nodes, edges = lineage(manifest, model)
    sys.stdout.write(to_mermaid(nodes, edges, model))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
