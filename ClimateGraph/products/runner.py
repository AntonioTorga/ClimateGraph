"""Running a plan: the steps in order, then each figure's layers ready to draw."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import xarray as xr

from ClimateGraph.config.plots import MatchConfig
from ClimateGraph.data.forms import UNITS, Form
from ClimateGraph.data.variables import to_unit
from ClimateGraph.ops import Comparison, aggregate_time, select
from ClimateGraph.selection import Selection
from ClimateGraph.utils.dataset_utils import dim_reduction, rest_reduction

from .build import FigureRecipe, Plan
from .needs import LayerNeed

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


def execute(plan: Plan) -> dict[str, object]:
    """Run every step once, in order; returns the results the figures read.

    A result of stations or rows is small, so it is loaded into memory as soon
    as it exists: the steps and figures after it reuse it instead of reading
    the sources again through a lazy chain. Grids stay lazy. Intermediate
    results are released once nothing else needs them.
    """
    graph = plan.graph
    leaves = {key for recipe in plan.figures for key in recipe.leaves.values()}
    remaining = graph.consumers()
    results: dict[str, object] = {}
    for key, node in graph.nodes.items():
        inputs = [results[k] for k in node.inputs]
        results[key] = _load_small(_run(plan, node, inputs))
        for k in node.inputs:
            remaining[k] -= 1
            if remaining[k] == 0 and k not in leaves:
                del results[k]
    return {k: v for k, v in results.items() if k in leaves}


def _load_small(result):
    """Load stations and rows into memory; leave grids lazy."""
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
                for need in recipe.needs
                if (layer := _layer(recipe, need, results, site)) is not None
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


def _layer(recipe: FigureRecipe, need: LayerNeed, results, site) -> LayerData | None:
    """One layer's arrays, or None when a source of it has no such station."""
    period = need.when if need.when is not None else recipe.slot["when"]
    data = {}
    for role, (source, var) in need.roles.items():
        form = results[recipe.leaves[(source, period)]]
        da = form.ds[var]
        if site is not None and "site" in da.dims:
            if site[1] not in form.ds["site"].values:
                return None
            da = da.sel(site=site[1])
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
    if not need.decoration:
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


def stamp(values) -> list:
    """Array values as plain Python, for messages."""
    return np.asarray(values).tolist()
