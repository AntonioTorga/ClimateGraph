"""A plan, written out: what each source reads, which steps are shared, how many figures."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .build import Plan

if TYPE_CHECKING:
    from .cache import Cache


def describe(plan: Plan, cache: Cache | None = None) -> list[str]:
    """Lines for ``ClimateGraph check --plan``; with a cache, which steps it already holds."""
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
    for node in graph.of("compare") + graph.of("aggregate"):
        saved = " [cached]" if cache is not None and _held(cache, node.key) else ""
        lines.append(
            f"  {node.label}: used by {', '.join(sorted(users.get(node.key, [])))}{saved}"
        )
    if cache is not None:
        steps = [k for k in graph.nodes if cache.cacheable(k)]
        held = sum(_held(cache, k) for k in steps)
        lines.append(f"Cache {cache.root}: {held} of {len(steps)} step(s) saved")
        cache.changes.clear()
    return lines


def _held(cache: Cache, key: str) -> bool:
    return cache.cacheable(key) and cache.valid(key)


def _mark(graph, key: str, plot: str, users: dict[str, set[str]]) -> None:
    if plot in users.setdefault(key, set()):
        return
    users[key].add(plot)
    for parent in graph.nodes[key].inputs:
        _mark(graph, parent, plot, users)
