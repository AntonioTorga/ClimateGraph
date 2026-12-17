"""Running a plan: the steps in order, then each figure's layers ready to draw."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import TYPE_CHECKING

import xarray as xr

from ClimateGraph.config.plots import MatchConfig
from ClimateGraph.data.forms import UNITS, Form
from ClimateGraph.data.variables import to_unit
from ClimateGraph.ops import Comparison, aggregate_time, select
from ClimateGraph.selection import Selection
from ClimateGraph.utils.dataset_utils import dim_reduction, rest_reduction

from .build import FigureRecipe, Plan
from .needs import LayerNeed

if TYPE_CHECKING:
    from .cache import Cache

log = logging.getLogger(__name__)


@dataclass
class LayerData:
    """One layer's data, reduced to the axes it draws."""

    need: LayerNeed
    data: dict[str, xr.DataArray]
    """Role to array; a single-variable layer has the role ``value``."""

    @property
    def empty(self) -> bool:
        return all(
            da.size == 0 or not bool(da.notnull().any()) for da in self.data.values()
        )


@dataclass
class FigureData:
    """Everything one figure draws."""

    plot: str
    type: str
    slot: dict
    """``var``, ``when``, ``where`` and, with ``per: site``, ``site`` and ``network``."""
    axes: list[str]
    """The axes that tell this plot's figures apart, for names and titles."""
    layers: list[LayerData] = field(default_factory=list)


def execute(
    plan: Plan,
    cache: Cache | None = None,
    *,
    force: bool = False,
    only_cache: bool = False,
) -> dict[str, object]:
    """Run the steps the figures need, once, in order; returns the results they read.

    With a cache, a step whose saved result is still valid is loaded instead
    of run, and the steps before it are not needed at all; every step that
    runs and can be saved is saved. ``force`` runs everything and saves it
    again; ``only_cache`` refuses to read any source.

    A result of stations or rows is small, so it is loaded into memory as soon
    as it exists: the steps and figures after it reuse it instead of reading
    the sources again through a lazy chain. Grids stay lazy. Intermediate
    results are released once nothing else needs them.

    Raises
    ------
    CacheMiss
        With ``only_cache``, when a needed step is not in the cache.
    """
    graph = plan.graph
    targets = _targets(plan)
    needed, cached = _needed(plan, targets, None if force else cache)
    if cache is not None:
        cache.report()
    if only_cache and any(graph.nodes[k].op == "ingest" for k in needed):
        from .cache import CacheMiss

        missing = [
            cache.name(k)
            for k in needed
            if cache is not None and cache.cacheable(k) and k not in cached
        ]
        raise CacheMiss(missing, cache.root if cache is not None else None)
    remaining = dict.fromkeys(needed, 0)
    for key in needed - cached:
        for k in graph.nodes[key].inputs:
            remaining[k] += 1
    results: dict[str, object] = {}
    saved = 0
    for key, node in graph.nodes.items():
        if key not in needed:
            continue
        if key in cached:
            results[key] = cache.load(key)
            continue
        results[key] = _load_small(_run(plan, node, [results[k] for k in node.inputs]))
        if cache is not None and cache.cacheable(key):
            cache.save(key, results[key])
            saved += 1
        for k in node.inputs:
            remaining[k] -= 1
            if remaining[k] == 0 and k not in targets:
                del results[k]
    if cache is not None:
        log.info(
            "Cache %s: %d step(s) loaded, %d computed and saved.",
            cache.root,
            len(cached),
            saved,
        )
    return {k: v for k, v in results.items() if k in targets}


def _targets(plan: Plan) -> set[str]:
    """The steps whose results the figures read: reduced grid layers, and every other leaf."""
    targets: set[str] = set()
    for recipe in plan.figures:
        targets |= set(recipe.reduced.values())
        for index, need in enumerate(recipe.needs):
            period = need.when if need.when is not None else recipe.slot["when"]
            for role, (source, _) in need.roles.items():
                if (index, role) not in recipe.reduced:
                    targets.add(recipe.leaves[(source, period)])
        # Station leaves also tell which stations the figure opens.
        targets |= {
            key
            for key in recipe.leaves.values()
            if plan.graph.nodes[key].kind not in ("grid", "layer")
        }
    return targets


def _needed(
    plan: Plan, targets: set[str], cache: Cache | None
) -> tuple[set[str], set[str]]:
    """The steps to load or run, and which of them load from the cache."""
    needed: set[str] = set()
    cached: set[str] = set()
    stack = list(targets)
    while stack:
        key = stack.pop()
        if key in needed:
            continue
        needed.add(key)
        if cache is not None and cache.cacheable(key) and cache.valid(key):
            cached.add(key)
            continue
        stack.extend(plan.graph.nodes[key].inputs)
    return needed, cached


def _load_small(result):
    """Load stations, rows and reduced layers into memory; leave grids lazy."""
    if isinstance(result, xr.DataArray):
        return result.load()
    forms = result.values() if isinstance(result, dict) else [result]
    for form in forms:
        if isinstance(form, Form) and form.kind != "grid":
            form.ds.load()
    return result


def _run(plan: Plan, node, inputs):
    p = node.params
    if node.op == "ingest":
        return plan.sources[p["source"]].ingest(
            vars=p["vars"], when=p["when"], sites=p["sites"]
        )
    if node.op == "select":
        form = inputs[0]
        where = (
            Selection(p["where"], plan.cfg.where[p["where"]]) if p["where"] else None
        )
        clip = (
            {p["clip"]: inputs[1] if len(inputs) > 1 else form} if p["clip"] else None
        )
        kept = [v for v in form.variables if v in p["vars"]]
        if kept != form.variables:
            form = type(form)(
                form.ds[kept] if kept else form.ds.drop_vars(form.variables), form.name
            )
        return select(
            form,
            when=p["when"],
            where=where,
            stations=plan.sources[p["source"]].stations,
            clip=clip,
        )
    if node.op == "units":
        form = inputs[0]
        ds = form.ds.copy()
        for var, unit in p["units"].items():
            if var in ds:
                ds[var] = to_unit(ds[var], unit)
        return type(form)(ds, form.name)
    if node.op == "compare":
        match = MatchConfig(**p["match"]) if p["match"] else None
        comparison = Comparison(p["compare"], match, p["units"], p["aggregates"])
        return comparison.apply(dict(zip(p["names"], inputs, strict=True)))
    if node.op == "pick":
        return inputs[0][p["source"]]
    if node.op == "aggregate":
        return aggregate_time(inputs[0], p["timestep"], p["methods"])
    if node.op == "reduce":
        layer = SimpleNamespace(
            reduce=p["reduce"],
            reduce_rest=p["rest"],
            x=p["x"],
            y=p["y"],
            unit=p["unit"],
        )
        return _reduced(inputs[0].ds[p["var"]], layer)
    raise ValueError(f"unknown step {node.op!r}")


def assemble(plan: Plan, results: dict[str, object]) -> list[FigureData]:
    """Every figure, with ``site`` opened, each layer reduced to its axes.

    A figure whose layers are all empty is left out, with a message naming it.
    """
    figures = []
    for recipe in plan.figures:
        for site in _sites(recipe, results) if recipe.per_site else [None]:
            slot = dict(recipe.slot)
            if site is not None:
                slot["network"], slot["site"] = site
            layers = [
                layer
                for index, need in enumerate(recipe.needs)
                if (layer := _layer(recipe, index, need, results, site)) is not None
            ]
            if not layers or all(
                layer.empty for layer in layers if not layer.need.decoration
            ):
                log.info(
                    "%s %s: no data to draw; skipped.", recipe.plot, _describe(slot)
                )
                continue
            figures.append(
                FigureData(
                    recipe.plot,
                    plan.cfg.plots[recipe.plot].type,
                    slot,
                    recipe.axes,
                    layers,
                )
            )
    return figures


def run(plan: Plan) -> list[FigureData]:
    """Execute a plan and assemble its figures."""
    return assemble(plan, execute(plan))


def _sites(recipe: FigureRecipe, results) -> list[tuple[str, str]]:
    """``(network, site)`` of every station the figure's sources hold, in order."""
    seen: dict[tuple[str, str], None] = {}
    for key in recipe.leaves.values():
        form = results.get(key)
        if isinstance(form, Form) and form.kind == "points":
            for network, site in zip(
                form.ds["network"].values, form.ds["site"].values, strict=True
            ):
                seen[(str(network), str(site))] = None
    return list(seen)


def _layer(
    recipe: FigureRecipe, index: int, need: LayerNeed, results, site
) -> LayerData | None:
    """One layer's arrays, or None when a source of it has no such station."""
    period = need.when if need.when is not None else recipe.slot["when"]
    data = {}
    for role, (source, var) in need.roles.items():
        reduced = recipe.reduced.get((index, role))
        if reduced is not None:
            data[role] = results[reduced]
            continue
        form = results[recipe.leaves[(source, period)]]
        da = form.ds[var]
        if site is not None and "site" in da.dims:
            # _sites holds each station as text, whatever type the file gave it.
            labels = [str(s) for s in form.ds["site"].values]
            if site[1] not in labels:
                return None
            da = da.isel(site=labels.index(site[1]))
        data[role] = _reduced(da, need)
    if len({source for source, _ in need.roles.values()}) > 1:
        data = dict(
            zip(
                data,
                xr.align(
                    *(d.reset_coords(drop=True) for d in data.values()), join="inner"
                ),
                strict=True,
            )
        )
    return LayerData(need, data)


def _reduced(da: xr.DataArray, need: LayerNeed) -> xr.DataArray:
    """``da`` with the layer's reductions, then, unless it decorates, everything off its axes."""
    attrs = dict(da.attrs)
    if need.reduce:
        da = dim_reduction(da, need.reduce, name=str(da.name))
    if need.reduce_rest:
        keep = set()
        for coord in (need.x, need.y):
            if coord is None:
                continue
            keep |= (
                set(da[coord].dims)
                if coord in da.coords
                else ({coord} if coord in da.dims else set())
            )
        rest = [d for d in da.dims if d not in keep]
        if rest:
            da = da.reduce(rest_reduction(need.reduce).func, rest)
    da.attrs = attrs
    if need.unit and attrs.get(UNITS):
        da = to_unit(da, need.unit)
    return da


def _describe(slot: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in slot.items() if v is not None)
