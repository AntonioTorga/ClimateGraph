"""What each figure needs, as layers.

Every plot type is described as layers, the way ``custom`` draws: a
``timeseries`` is one ``series`` per compared source, a ``spatial-overlay`` is
a field and stations on top. The planner prepares data per layer, so a figure
comparing two variables, or two levels of one variable, is two layers of the
same source.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ClimateGraph.config.model import ConfigFile
from ClimateGraph.config.plots import (
    CustomPlot,
    ScatterPlot,
    SpatialMapPlot,
    SpatialOverlayPlot,
    TimeCyclePlot,
    TimeSeriesPlot,
)
from ClimateGraph.plot.primitive import Primitive


@dataclass
class LayerNeed:
    """The data one layer draws."""

    kind: str
    """The primitive (``series``, ``contourf``, ``points``...) or decoration that draws it."""
    roles: dict[str, tuple[str, str]]
    """Role to ``(source, variable)``; a single-variable layer has the role ``value``."""
    x: str | None = None
    y: str | None = None
    reduce: dict = field(default_factory=dict)
    """Per-dimension reductions, the plot's under the layer's."""
    when: str | None = None
    """A period of its own, overriding the figure's."""
    unit: str | None = None
    label: str | None = None
    decoration: bool = False
    """Decorations keep every dimension ``reduce`` does not name."""
    reduce_rest: bool = True
    """Collapse every dimension off the axes; False for decorations and for
    primitives that draw from the samples (a band's spread across stations)."""
    by_role: bool = False
    """The primitive takes its data as a Dataset keyed by role, even for one role."""
    config: object = None
    """The layer or decoration config, for drawing."""


def needs_of(cfg: ConfigFile, plot, var: str | None) -> list[LayerNeed]:
    """The layers a figure of ``plot`` draws for the variable ``var``."""
    base = dict(plot.reduce or {})
    if isinstance(plot, (TimeSeriesPlot, TimeCyclePlot)):
        return [
            LayerNeed("series", {"value": (s, var)}, x="time", reduce=base, label=s)
            for s in plot.compare
        ]
    if isinstance(plot, ScatterPlot):
        x_source, y_source = plot.compare
        return [
            LayerNeed(
                "scatter",
                {"x": (x_source, var), "y": (y_source, var)},
                x=plot.dimension,
                reduce=base,
            )
        ]
    if isinstance(plot, SpatialMapPlot):
        return [_map_layer(cfg, plot.source, var, base)]
    if isinstance(plot, SpatialOverlayPlot):
        grid, stations = plot.sources
        return [_map_layer(cfg, grid, var, base), _map_layer(cfg, stations, var, base)]
    if isinstance(plot, CustomPlot):
        return [_custom_layer(layer, var, base) for layer in plot.layers] + [
            need
            for need in (_decoration(d, var, base) for d in plot.decorations)
            if need is not None
        ]
    raise TypeError(f"no layers known for a {type(plot).__name__}")


def _map_layer(cfg: ConfigFile, source: str, var: str, base: dict) -> LayerNeed:
    kind = "contourf" if cfg.sources[source].form == "grid" else "points"
    return LayerNeed(
        kind,
        {"value": (source, var)},
        x="longitude",
        y="latitude",
        reduce=base,
        label=source,
    )


def _custom_layer(layer, var: str | None, base: dict) -> LayerNeed:
    primitive = Primitive.get_primitive_class(layer.type)
    own_var = layer.var or var
    declared = primitive.required_vars(layer, own_var)
    roles = declared or {"value": (layer.dataset, own_var)}
    return LayerNeed(
        layer.type,
        {role: (source, v) for role, (source, v) in roles.items()},
        x=layer.x,
        y=layer.y,
        reduce={**base, **(layer.dim_reduce or {})},
        when=layer.time,
        unit=layer.unit,
        label=layer.label,
        config=layer,
        reduce_rest=primitive.reduces_to_axes,
        by_role=bool(declared),
    )


def _decoration(decoration, var: str | None, base: dict) -> LayerNeed | None:
    roles = (
        {"value": (decoration.dataset, decoration.var or var)}
        if decoration.dataset
        else {}
    )
    return LayerNeed(
        decoration.type,
        roles,
        x=decoration.x,
        reduce={**base, **(decoration.dim_reduce or {})},
        when=decoration.time,
        unit=decoration.unit,
        label=decoration.label,
        decoration=True,
        reduce_rest=False,
        config=decoration,
    )
