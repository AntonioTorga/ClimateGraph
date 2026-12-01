"""A plan, written out: what each source reads, which steps are shared, how many figures."""

from __future__ import annotations

from .build import Plan


def describe(plan: Plan) -> list[str]:
    """Lines for ``ClimateGraph check --plan``."""
    graph = plan.graph
    users: dict[str, set[str]] = {}
    for recipe in plan.figures:
        for key in recipe.leaves.values():
            _mark(graph, key, recipe.plot, users)
    counts = {
        op: len(graph.of(op))
        for op in ("ingest", "select", "units", "compare", "aggregate")
    }
    lines = [
        f"Plan: {counts['ingest']} read(s), {counts['select']} selection(s), "
        f"{counts['compare']} comparison(s), {counts['aggregate']} aggregation(s); "
        f"{len(plan.figures)} figure group(s)"
    ]
    for node in graph.of("ingest"):
        read = plan.reads[node.params["source"]]
        vars_ = ", ".join(read["vars"]) or "places only"
        when = " + ".join(read["when"]) if read["when"] else "every period"
        sites = f"{len(read['sites'])} station(s)" if read["sites"] else "every station"
        source = plan.sources[node.params["source"]]
        stations = f", {sites}" if source.kind == "points" else ""
        lines.append(f"  read {node.params['source']}: {vars_}; {when}{stations}")
    for node in graph.of("compare"):
        lines.append(
            f"  {node.label}: used by {', '.join(sorted(users.get(node.key, [])))}"
        )
    for node in graph.of("aggregate"):
        lines.append(
            f"  {node.label}: used by {', '.join(sorted(users.get(node.key, [])))}"
        )
    return lines


def _mark(graph, key: str, plot: str, users: dict[str, set[str]]) -> None:
    if plot in users.setdefault(key, set()):
        return
    users[key].add(plot)
    for parent in graph.nodes[key].inputs:
        _mark(graph, parent, plot, users)
