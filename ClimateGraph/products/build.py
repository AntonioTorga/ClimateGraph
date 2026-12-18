"""From a v2 control file to a product graph and the figures it feeds.

Two passes. The first collects, for every source, what all its uses ask for —
variables, periods, stations — so each source is read once. The second adds the
steps: ingest, then per plot, period and place, select → units → comparison →
time aggregation, and for a layer drawn from a grid, its reduction to the axes
it draws.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ClimateGraph.config.model import ConfigFile
from ClimateGraph.config.plots import CustomPlot, MatchConfig
from ClimateGraph.data.source import Source
from ClimateGraph.data.variables import Catalog

from .graph import Graph
from .needs import LayerNeed, needs_of
from .slots import active_axes, static_slots

ALL = "*"


@dataclass
class FigureRecipe:
    """A figure (before its stations open), the layers it draws and where their data comes from."""

    plot: str
    slot: dict
    needs: list[LayerNeed]
    leaves: dict[tuple[str, str | None], str]
    """``(source, period)`` to the key of the step whose result the layers read."""
    axes: list[str]
    per_site: bool
    reduced: dict[tuple[int, str], str] = field(default_factory=dict)
    """``(layer index, role)`` to the step that reduces a grid layer to its axes."""


@dataclass
class Plan:
    """The graph, the figures, and the sources behind them."""

    cfg: ConfigFile
    graph: Graph
    figures: list[FigureRecipe]
    sources: dict[str, Source]
    catalog: Catalog
    reads: dict[str, dict] = field(default_factory=dict)
    """Per source, what its one read asks for."""


@dataclass
class _Use:
    """One plot x period x place, before the steps exist."""

    plot: str
    when: str | None
    where: str | None
    sources: dict[str, set[str]]
    """Source to the variables this use reads from it (empty for places only)."""


def build(cfg: ConfigFile) -> Plan:
    """Plan everything a control file asks for. Reads no data, except station tables."""
    sources = {name: Source(name, config) for name, config in cfg.sources.items()}
    catalog = Catalog(cfg.variables)
    groups = _groups(cfg)
    reads = _reads(cfg, sources, groups)
    graph = Graph()
    ingest = {
        name: graph.add(
            "ingest",
            {
                "source": name,
                **read,
                "definition": cfg.sources[name].model_dump(
                    mode="json", exclude_none=True
                ),
            },
            label=f"read {name}",
            kind=sources[name].kind,
        )
        for name, read in reads.items()
    }
    recipes = []
    for (plot_name, _, where), group in groups.items():
        plot = cfg.plots[plot_name]
        leaves = {}
        for period, use in group["uses"].items():
            leaves.update(
                _pipeline(
                    cfg,
                    sources,
                    catalog,
                    graph,
                    ingest,
                    plot_name,
                    plot,
                    period,
                    where,
                    use,
                )
            )
        for slot, needs in group["figures"]:
            recipes.append(
                FigureRecipe(
                    plot_name,
                    slot,
                    needs,
                    leaves,
                    active_axes(cfg, plot),
                    "site" in plot.per,
                    _reductions(graph, leaves, slot, needs, where),
                )
            )
    return Plan(cfg, graph, recipes, sources, catalog, reads)


def _reductions(graph: Graph, leaves: dict, slot: dict, needs, where) -> dict:
    """A ``reduce`` step for every role a layer reads from a grid."""
    reduced = {}
    for index, need in enumerate(needs):
        period = need.when if need.when is not None else slot["when"]
        for role, (source, var) in need.roles.items():
            leaf = leaves[(source, period)]
            if graph.nodes[leaf].kind != "grid":
                continue
            reduced[(index, role)] = graph.add(
                "reduce",
                {
                    "source": source,
                    "var": var,
                    "when": period,
                    "where": where,
                    "reduce": need.reduce,
                    "x": need.x,
                    "y": need.y,
                    "rest": need.reduce_rest,
                    "unit": need.unit,
                },
                (leaf,),
                label=f"reduce {source} {var}",
                kind="layer",
            )
    return reduced


def _groups(cfg: ConfigFile) -> dict:
    """Per plot x period x place: the figures, and per layer period the sources and variables used."""
    groups: dict = {}
    for name, plot in cfg.plots.items():
        for slot in static_slots(cfg, plot):
            group = groups.setdefault(
                (name, slot["when"], slot["where"]), {"figures": [], "uses": {}}
            )
            needs = needs_of(cfg, plot, slot["var"])
            group["figures"].append((slot, needs))
            for need in needs:
                period = need.when if need.when is not None else slot["when"]
                use = group["uses"].setdefault(
                    period, _Use(name, period, slot["where"], {})
                )
                for source, var in need.roles.values():
                    use.sources.setdefault(source, set()).add(var)
            for use in group["uses"].values():
                for source in _places_only(cfg, plot, slot["where"]):
                    use.sources.setdefault(source, set())
    return groups


def _places_only(cfg: ConfigFile, plot, where: str | None) -> list[str]:
    """Sources a use needs for their places only: the ``onto`` support and ``clip_to``."""
    names = []
    support = plot.support_source()
    if support:
        names.append(support)
    if where and cfg.where[where].clip_to:
        names.append(cfg.where[where].clip_to)
    return names


def _reads(
    cfg: ConfigFile, sources: dict[str, Source], groups: dict
) -> dict[str, dict]:
    """Per source, the union of what its uses ask: variables, periods and stations."""
    reads: dict[str, dict] = {}
    for (_, _, where), group in groups.items():
        for period, use in group["uses"].items():
            for name, variables in use.sources.items():
                read = reads.setdefault(
                    name, {"vars": set(), "when": set(), "sites": set()}
                )
                read["vars"] |= {v for v in variables if v}
                read["when"].add(period if period is not None else ALL)
                keys = _site_keys(cfg, sources[name], where)
                read["sites"] |= {ALL} if keys is None else set(keys)
    return {
        name: {
            "vars": sorted(read["vars"]),
            "when": None if ALL in read["when"] else sorted(read["when"]),
            "sites": None if ALL in read["sites"] else sorted(read["sites"]),
        }
        for name, read in reads.items()
    }


def _site_keys(cfg: ConfigFile, source: Source, where: str | None) -> list[str] | None:
    """The stations of ``source`` a place names; None when it keeps them all or only the data can tell."""
    if where is None or source.kind != "points" or source.config.points is not None:
        return None
    entry = cfg.where[where]
    if entry.sites is None or any(
        getattr(entry, k) is not None for k in ("polygon", "shapefile", "clip_to")
    ):
        return None
    if source.stations is None:
        return None
    return source.site_keys(entry.sites)


def _pipeline(
    cfg, sources, catalog, graph, ingest, plot_name, plot, period, where, use
) -> dict:
    """The steps of one plot x period x place; returns its leaves by ``(source, period)``."""
    clip = cfg.where[where].clip_to if where else None
    units = {
        var: _unit(cfg, catalog, plot, var)
        for variables in use.sources.values()
        for var in variables
        if var
    }
    prepared = {}
    for name, variables in use.sources.items():
        inputs = (ingest[name],) + ((ingest[clip],) if clip and clip != name else ())
        kind = sources[name].kind
        selected = graph.add(
            "select",
            {
                "source": name,
                "when": period,
                "where": where,
                "vars": sorted(v for v in variables if v),
                "clip": clip,
            },
            inputs,
            label=f"select {name}"
            + (f" in {where}" if where else "")
            + (f" for {period}" if period else ""),
            kind=kind,
        )
        own_units = {v: units[v] for v in sorted(variables) if v and units.get(v)}
        prepared[name] = (
            graph.add(
                "units",
                {"units": own_units},
                (selected,),
                label=f"units {name}",
                kind=kind,
            )
            if own_units
            else selected
        )

    compared = getattr(plot, "compare", None)
    if plot_match(plot).support == "own":
        # A non-co-sampled comparison: every source stays on its own places.
        compared = None
    results = dict(prepared)
    if compared:
        names = list(compared) + [
            n for n in [plot.support_source()] if n and n not in compared
        ]
        aggregates = {var: catalog.aggregate(var) for var in units}
        comparison = graph.add(
            "compare",
            {
                "compare": list(compared),
                "match": plot_match(plot).model_dump(),
                "units": units,
                "aggregates": aggregates,
                "names": names,
            },
            tuple(prepared[n] for n in names),
            label=f"compare {', '.join(compared)}",
            kind=_support_kind({sources[n].kind for n in names}),
        )
        for name in compared:
            results[name] = graph.add(
                "pick",
                {"source": name},
                (comparison,),
                label=f"{name} on the support",
                kind=graph.nodes[comparison].kind,
            )

    timestep = getattr(plot, "timestep", None)
    leaves = {}
    for name, key in results.items():
        if timestep is not None and name not in _places_only(cfg, plot, where):
            variables = sorted(v for v in use.sources[name] if v)
            methods = {var: catalog.aggregate(var) for var in variables}
            key = graph.add(
                "aggregate",
                {"timestep": timestep.freq, "step": timestep.value, "methods": methods},
                (key,),
                label=f"aggregate {name} to {timestep.value}",
                kind=graph.nodes[key].kind,
            )
        leaves[(name, period)] = key
    return leaves


def _support_kind(kinds: set[str]) -> str:
    """The form compared sources end up in: rows if any, else stations if any, else a grid."""
    for kind in ("obs", "points"):
        if kind in kinds:
            return kind
    return "grid"


def plot_match(plot) -> MatchConfig:
    """A plot's ``match``, or the defaults."""
    return getattr(plot, "match", None) or MatchConfig()


def _unit(cfg: ConfigFile, catalog: Catalog, plot, var: str) -> str | None:
    """The unit a plot draws a variable in: its own, else the catalog's."""
    if isinstance(plot.vars, dict) and plot.vars.get(var):
        return plot.vars[var]
    if isinstance(plot, CustomPlot):
        units = {layer.unit for layer in plot.layers if layer.unit and layer.var == var}
        if len(units) == 1:
            return units.pop()
    return catalog.unit(var)
