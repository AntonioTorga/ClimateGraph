"""Drawing v2 figures with the primitives and decorations ``custom`` uses.

The planner hands over each figure's layers already prepared; this module only
draws them. Named plot types are presets over the same primitives, drawn the
way v1 drew them, so ``custom`` and the named types share one engine.
"""

from __future__ import annotations

import contextlib
import logging
import math
from pathlib import Path
from string import Formatter

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from ClimateGraph.config.model import ConfigFile
from ClimateGraph.config.plots import (
    CustomPlot,
    ScatterPlot,
    SpatialMapPlot,
    SpatialOverlayPlot,
    TimeCyclePlot,
    TimeSeriesPlot,
)
from ClimateGraph.products.runner import FigureData, LayerData
from ClimateGraph.utils.general_utils import (
    CRSEnum,
    angular_ticks,
    calendar_bucket,
    expand,
    interval_stamp,
    to_angular,
)
from ClimateGraph.utils.geo_utils import pad_extent
from ClimateGraph.utils.plot_utils import compose_filename, slugify

from .axes import FIGURE_KWARGS, SAVEFIG_KWARGS, decorate_axes
from .decorator import Decorator
from .primitive import Primitive
from .primitives import ContourFillConfig, PointsConfig, SeriesConfig

log = logging.getLogger(__name__)

# Marks a figure whose sources were not put on one support.
NOT_COSAMPLED = "not co-sampled: each source over its own space"


def render(figure: FigureData, cfg: ConfigFile) -> Path:
    """Draw one figure and write it; returns the file written."""
    plot = cfg.plots[figure.plot]
    defaults = {"figsize": (8, 5)} if isinstance(plot, TimeCyclePlot) else {}
    fig = plt.figure(**_figure_kwargs(plot, defaults))
    try:
        if isinstance(plot, (SpatialMapPlot, SpatialOverlayPlot)):
            _draw_map(fig, plot, figure)
        elif isinstance(plot, ScatterPlot):
            _draw_scatter(fig, plot, figure)
        elif isinstance(plot, TimeCyclePlot):
            _draw_cycle(fig, plot, figure)
        else:
            _draw_layers(fig, plot, figure)
        tokens, file_tokens = _tokens(plot, figure)
        fig.suptitle(_title(plot, figure, tokens))
        match = getattr(plot, "match", None)
        if match is not None and match.support == "own":
            fig.text(0.01, 0.01, NOT_COSAMPLED, fontsize=7, style="italic", alpha=0.7)
        decorate_axes(fig, plot.grid, plot.xticks, plot.yticks, figure.plot)
        fmt = plot.style.get("format", cfg.environment.figure.format)
        name = compose_filename(
            _filename_template(plot, figure), file_tokens, figure.axes, fmt
        )
        target = Path(cfg.environment.output) / figure.plot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        save = {"dpi": cfg.environment.figure.dpi, "format": fmt, "transparent": False}
        save.update({k: v for k, v in plot.style.items() if k in SAVEFIG_KWARGS})
        fig.savefig(target, **save)
        log.debug("wrote %s", target)
        return target
    finally:
        plt.close(fig)


# ---- the parts every figure has ---------------------------------------------


def _figure_kwargs(plot, defaults: dict) -> dict:
    merged = {"figsize": (6, 6), "layout": "constrained", **defaults}
    merged.update({k: v for k, v in plot.style.items() if k in FIGURE_KWARGS})
    return merged


def _unit_label(name: str, unit: str | None) -> str:
    return f"{name} [{unit}]" if unit else name


def _unit_of(layers: list[LayerData]) -> str | None:
    for layer in layers:
        for da in layer.data.values():
            if da.attrs.get("units"):
                return da.attrs["units"]
    return None


def _tokens(plot, figure: FigureData) -> tuple[dict, dict]:
    """The template vocabulary for this figure: to read, and to save under."""
    slot = figure.slot
    display = {
        "var": slot.get("var") or "+".join(dict.fromkeys(_layer_vars(figure))),
        "when": interval_stamp(slot["when"]) if slot.get("when") else "",
        "where": slot.get("where") or "",
        "site": slot.get("site") or "",
        "source": "+".join(plot.plot_sources()),
    }
    safe = {
        **display,
        "where": slugify(display["where"]),
        "site": slugify(display["site"]),
    }
    return display, safe


def _layer_vars(figure: FigureData) -> list[str]:
    return [
        var
        for layer in figure.layers
        if not layer.need.decoration
        for _, var in layer.need.roles.values()
        if var
    ]


def _default_title(plot) -> str:
    if isinstance(plot, TimeSeriesPlot):
        return "Timeseries comparison of {var}"
    if isinstance(plot, ScatterPlot):
        return f"Scatter comparison of {{var}} between {plot.compare[0]} and {plot.compare[1]}"
    if isinstance(plot, SpatialOverlayPlot):
        return f"Spatial overlay comparison of {{var}} between {plot.sources[0]} and {plot.sources[1]}"
    if isinstance(plot, SpatialMapPlot):
        return f"Spatial map of {{var}} for {plot.source}"
    if isinstance(plot, TimeCyclePlot):
        return f"{plot.time_buckets.accessor.capitalize()} cycle of {{var}}"
    return plot.title or ""


def _title(plot, figure: FigureData, tokens: dict) -> str:
    """The title, with every axis that tells figures apart and it does not name appended."""
    template = plot.title or _default_title(plot)
    if isinstance(plot, CustomPlot) and not plot.title:
        template = ""
    named = {name for _, name, _, _ in Formatter().parse(template) if name}
    title = template.format(**tokens)
    extra = [
        tokens[axis] for axis in figure.axes if axis not in named and tokens.get(axis)
    ]
    if isinstance(plot, CustomPlot) and not plot.title:
        return " — ".join([figure.plot, *extra])
    return " — ".join([title, *extra]) if title else " — ".join(extra)


def _filename_template(plot, figure: FigureData) -> str:
    """The plot's own template, or v1's scheme without empty pieces."""
    if plot.filename:
        return plot.filename
    prefix = {
        TimeSeriesPlot: "ts",
        ScatterPlot: "scatter",
        SpatialOverlayPlot: "spatial_overlay",
        SpatialMapPlot: "spatial_map",
        TimeCyclePlot: "cycle",
        CustomPlot: "custom",
    }[type(plot)]
    parts = [prefix]
    if isinstance(plot, TimeCyclePlot):
        parts.append(plot.time_buckets.accessor)
    slot = figure.slot
    parts += [f"{{{axis}}}" for axis in ("where", "site") if slot.get(axis)]
    parts.append("{var}")
    if isinstance(plot, SpatialOverlayPlot):
        parts += list(plot.sources)
    elif isinstance(plot, SpatialMapPlot):
        parts.append(plot.source)
    if slot.get("when"):
        parts.append("{when}")
    return "-".join(parts)


# ---- custom, and the presets drawn as layers -------------------------------


def _draw_layers(fig, plot, figure: FigureData) -> None:
    """Every layer with its primitive, then the decorations, on shared axes."""
    projection = plot.projection.mpl if isinstance(plot, CustomPlot) else None
    ax = fig.add_subplot(1, 1, 1, projection=projection)
    angular = getattr(plot, "angular", None)
    if angular is not None:
        _setup_angular(ax, angular)
    colorbar, legend, unit = None, False, _unit_of(figure.layers)
    for layer in figure.layers:
        if layer.need.decoration:
            continue
        config = layer.need.config or SeriesConfig(
            type="series", dataset=layer.need.label, x=layer.need.x
        )
        primitive = Primitive.get_primitive_class(layer.need.kind)(figure.plot, config)
        data = _layer_input(layer, angular)
        var = next(iter(layer.need.roles.values()))[1]
        label = layer.need.label if layer.need.label is not None else var
        artist = primitive.render(ax, data, x=layer.need.x, y=layer.need.y, label=label)
        if primitive.wants_colorbar and colorbar is None:
            colorbar = (
                artist,
                plot.colorbar_label or _unit_label(var, _unit_of([layer])),
            )
        legend |= primitive.wants_legend
    legend |= _decorate(ax, figure, angular)
    if angular is None and _time_on_x(figure):
        _format_dates(ax)
    if colorbar is not None:
        fig.colorbar(colorbar[0], ax=ax, orientation="vertical", label=colorbar[1])
    if legend:
        ax.legend()
    names = "+".join(dict.fromkeys(_layer_vars(figure)))
    if isinstance(plot, TimeSeriesPlot):
        ax.set_xlabel(plot.xlabel or "Time")
        ax.set_ylabel(plot.ylabel or _unit_label(names, unit))
    else:
        if plot.xlabel:
            ax.set_xlabel(plot.xlabel)
        if plot.ylabel or (colorbar is None and not ax.get_ylabel()):
            ax.set_ylabel(plot.ylabel or _unit_label(names, unit))


def _time_on_x(figure: FigureData) -> bool:
    """Whether the layers draw against a datetime x coordinate."""
    for layer in figure.layers:
        x = layer.need.x
        for da in layer.data.values():
            if x in da.coords and np.issubdtype(da[x].dtype, np.datetime64):
                return True
    return False


def _format_dates(ax) -> None:
    """Date ticks that do not overlap: as few labels as fit, each as short as it can be."""
    locator = mdates.AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))


def _layer_input(layer: LayerData, angular):
    """A lone array for a single-variable layer, a Dataset keyed by role otherwise."""
    data = dict(layer.data)
    if angular is not None and layer.need.x is not None:
        data = {
            role: to_angular(da, layer.need.x, angular.turn, cycle=angular.cycle)
            for role, da in data.items()
        }
    if list(data) == ["value"] and not layer.need.by_role:
        return data["value"]
    attrs = {}
    if "value" in data:
        var = layer.need.roles["value"][1]
        attrs["value_label"] = _unit_label(var, data["value"].attrs.get("units"))
    return xr.Dataset(data, attrs=attrs)


def _decorate(ax, figure: FigureData, angular) -> bool:
    """Draw the decorations over the finished layers; whether any wants a legend entry."""
    wants_legend = False
    for layer in figure.layers:
        if not layer.need.decoration:
            continue
        da = None
        if "value" in layer.data:
            da = layer.data["value"]
            if angular is not None and layer.need.x is not None:
                da = to_angular(da, layer.need.x, angular.turn, cycle=angular.cycle)
        for slots, one in expand(layer.need.config):
            if one.label is not None:
                with contextlib.suppress(KeyError, IndexError, ValueError):
                    one = one.model_copy(update={"label": one.label.format(**slots)})
            decorator = Decorator.get_decorator_class(one.type)(figure.plot, one)
            decorator.draw(ax, da)
            wants_legend |= decorator.wants_legend
    return wants_legend


def _setup_angular(ax, angular) -> None:
    ax.set_theta_zero_location(angular.theta_zero)
    ax.set_theta_direction(-1 if angular.direction == "clockwise" else 1)
    positions, labels = angular_ticks(
        angular.turn, zero=angular.theta_zero, direction=angular.direction
    )
    ax.set_xticks(positions)
    ax.set_xticklabels(labels)
    if angular.rlabel_position is not None:
        ax.set_rlabel_position(angular.rlabel_position)


# ---- presets that need more than a primitive --------------------------------


def _draw_scatter(fig, plot: ScatterPlot, figure: FigureData) -> None:
    """Values of one source against the other's, with the 1:1 line."""
    (layer,) = figure.layers
    x, y = layer.data["x"], layer.data["y"]
    ax = fig.add_subplot(1, 1, 1)
    low = math.floor(np.nanmin([np.nanmin(x), np.nanmin(y)]))
    high = math.ceil(np.nanmax([np.nanmax(x), np.nanmax(y)]))
    var, unit = figure.slot["var"], _unit_of([layer])
    x_name, y_name = plot.compare
    ax.set_xlabel(plot.xlabel or f"{_unit_label(var, unit)}, {x_name}")
    ax.set_ylabel(plot.ylabel or f"{_unit_label(var, unit)}, {y_name}")
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.scatter(
        x.values,
        y.values,
        **{
            k: v
            for k, v in plot.style.items()
            if k not in FIGURE_KWARGS | SAVEFIG_KWARGS
        },
    )
    line = [low + i * (high - low) / 5 for i in range(6)]
    ax.plot(line, line)


def _draw_cycle(fig, plot: TimeCyclePlot, figure: FigureData) -> None:
    """Each source's mean per bucket of the cycle; the first gets its spread as a band."""
    accessor = plot.time_buckets.accessor
    ax = fig.add_subplot(1, 1, 1)
    ticks = None
    for i, layer in enumerate(figure.layers):
        da = layer.data["value"]
        grouped = da.groupby(calendar_bucket(da["time"], plot.time_buckets))
        mean = grouped.mean("time", skipna=True)
        values = mean[accessor].values
        ticks = values if ticks is None else ticks
        Primitive.get_primitive_class("series")(
            figure.plot,
            SeriesConfig(type="series", dataset=layer.need.label, x=accessor),
        ).render(ax, mean, x=accessor, y=None, label=layer.need.label)
        if i == 0:
            std = grouped.std("time", skipna=True)
            ax.fill_between(values, (mean - std).values, (mean + std).values, alpha=0.2)
    if ticks is not None:
        # The ticks sit at the buckets the lines are drawn at.
        ax.set_xticks(list(ticks))
        ax.set_xticklabels([str(t) for t in ticks])
    ax.set_xlabel(plot.xlabel or accessor.capitalize())
    ax.set_ylabel(
        plot.ylabel or _unit_label(figure.slot["var"], _unit_of(figure.layers))
    )
    ax.legend()


def _draw_map(fig, plot, figure: FigureData) -> None:
    """Fields and stations on a map, one colour scale for all of them."""
    crs = (plot.crs or CRSEnum.platecarree).crs()
    ax = fig.add_subplot(1, 1, 1, projection=crs)
    if plot.coastlines:
        ax.coastlines()
    if plot.borders:
        ax.add_feature(cfeature.BORDERS)
    values = [
        np.asarray(layer.data["value"].values, dtype=float) for layer in figure.layers
    ]
    finite = (
        np.concatenate([v[np.isfinite(v)].ravel() for v in values])
        if values
        else np.array([])
    )
    vmin, vmax = (finite.min(), finite.max()) if finite.size else (0.0, 1.0)
    norm = mpl.colors.Normalize(vmin=vmin, vmax=vmax)
    lons, lats = [], []
    for layer in figure.layers:
        da = layer.data["value"]
        common = {
            "dataset": layer.need.label,
            "x": "longitude",
            "y": "latitude",
            "cmap": plot.cmap,
            "transform": ccrs.PlateCarree(),
            "norm": norm,
        }
        if layer.need.kind == "contourf":
            config = ContourFillConfig(type="contourf", levels=plot.levels, **common)
        else:
            # Without a markersize option, matplotlib's default marker area.
            markersize = getattr(
                plot, "markersize", mpl.rcParams["lines.markersize"] ** 2
            )
            config = PointsConfig(
                type="points", markersize=markersize, drop_nans=plot.drop_nans, **common
            )
        Primitive.get_primitive_class(layer.need.kind)(figure.plot, config).render(
            ax, da, x="longitude", y="latitude", label=layer.need.label
        )
        lons.append(np.asarray(da["longitude"].values).ravel())
        lats.append(np.asarray(da["latitude"].values).ravel())
    if plot.bbox is not None:
        lon_min, lat_min, lon_max, lat_max = plot.bbox
    else:
        # Where every layer has data: for an overlay, the field around the stations.
        lon_min = max(np.nanmin(lon) for lon in lons)
        lon_max = min(np.nanmax(lon) for lon in lons)
        lat_min = max(np.nanmin(lat) for lat in lats)
        lat_max = min(np.nanmax(lat) for lat in lats)
        lon_min, lon_max, lat_min, lat_max = pad_extent(
            lon_min, lon_max, lat_min, lat_max, plot.padding
        )
    ax.set_extent([lon_min, lon_max, lat_min, lat_max], crs=crs)
    label = plot.colorbar_label or _unit_label(
        figure.slot["var"], _unit_of(figure.layers)
    )
    fig.colorbar(
        mpl.cm.ScalarMappable(norm=norm, cmap=plot.cmap),
        ax=ax,
        orientation="vertical",
        label=label,
    )
