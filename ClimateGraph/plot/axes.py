"""Drawing helpers both plotting paths share: figure and save options, axis decoration.

Nothing here knows about data or configs beyond the plain values it is given,
so v1's plots and v2's renderer decorate and write figures the same way.
"""

from __future__ import annotations

import logging

import matplotlib as mpl
import numpy as np
from matplotlib.projections.polar import PolarAxes

log = logging.getLogger(__name__)


def grid_style(grid) -> dict:
    """Matplotlib line kwargs for the reference lines."""
    return {
        "color": grid.color,
        "alpha": grid.alpha,
        "linestyle": grid.linestyle,
        "linewidth": grid.linewidth,
    }


def grid_positions(
    lo: float,
    hi: float,
    spec: int | str,
    offset: float = 0.0,
    tick_locs: list[float] | None = None,
) -> list[float]:
    """Where to draw an axis's reference lines.

    Two modes:

    - ``spec == "ticks"``: one line per major tick (``tick_locs``), spaced by the
      median gap between them.
    - ``spec`` an int N: exactly N evenly-spaced *interior* lines — none land on
      the spines — spaced by ``(hi - lo) / (N + 1)``.

    ``offset`` then shifts every position by that fraction of the spacing (0.5 =
    midway between neighbours), and anything pushed outside ``(lo, hi)`` is dropped
    so lines never draw over the frame.

    Parameters
    ----------
    lo, hi : float
        The axis limits.
    spec : int | str
        ``"ticks"`` or the number of interior lines wanted.
    offset : float, optional
        Shift as a fraction of the line spacing, by default 0.0.
    tick_locs : list[float] | None, optional
        Major tick locations, required for the ``"ticks"`` mode.

    Returns
    -------
    list[float]
        Positions to draw lines at, clipped to the axis interior.
    """
    if spec == "ticks":
        base = [t for t in (tick_locs or []) if lo <= t <= hi]
        if len(base) < 2:
            spacing = (hi - lo) if base else 0.0
        else:
            spacing = float(np.median(np.diff(sorted(base))))
    else:
        n = int(spec)
        if n < 1:
            return []
        spacing = (hi - lo) / (n + 1)
        base = list(np.linspace(lo, hi, n + 2)[1:-1])

    shift = offset * spacing
    return [p + shift for p in base if lo < p + shift < hi]


FIGURE_KWARGS = {
    "figsize",
    "dpi",
    "layout",
    "facecolor",
    "edgecolor",
    "frameon",
    "linewidth",
}
SAVEFIG_KWARGS = {
    "dpi",
    "format",
    "transparent",
    "bbox_inches",
    "pad_inches",
    "facecolor",
    "edgecolor",
    "orientation",
}


def apply_grid(ax, grid, is_geo: bool) -> None:
    """Draw the dashed reference lines on one axes."""
    style = grid_style(grid)
    positions = {}
    for axis, spec in (("x", grid.x), ("y", grid.y)):
        if spec is None:
            continue
        lo, hi = ax.get_xlim() if axis == "x" else ax.get_ylim()
        ticks = ax.get_xticks().tolist() if axis == "x" else ax.get_yticks().tolist()
        positions[axis] = grid_positions(lo, hi, spec, grid.offset, ticks)

    if not positions:
        return

    if is_geo:
        locs = {}
        if "x" in positions:
            locs["xlocs"] = positions["x"]
        if "y" in positions:
            locs["ylocs"] = positions["y"]
        ax.gridlines(draw_labels=False, **locs, **style)
        return

    for value in positions.get("x", []):
        ax.axvline(value, zorder=0, **style)
    for value in positions.get("y", []):
        ax.axhline(value, zorder=0, **style)


def decorate_axes(
    figure: mpl.figure.Figure, grid, xticks, yticks, name: str = ""
) -> None:
    """Apply reference lines and named ticks to every data axes of a figure.

    Colorbar axes are skipped. Cartopy ``GeoAxes`` route their grid through
    ``gridlines()`` (a proper geographic graticule) using the same computed
    positions as regular axes, so the count and offset behave identically.
    Named ticks are skipped on GeoAxes — they need an explicit ``crs=``.
    """
    if grid is None and not xticks and not yticks:
        return

    for ax in figure.axes:
        if ax.get_label() == "<colorbar>":
            continue
        is_geo = hasattr(ax, "projection")
        # On polar axes a vline is a radial spoke and an hline a circle,
        # so the computed Cartesian positions mean nothing.
        is_polar = isinstance(ax, PolarAxes)

        if grid is not None:
            if is_polar:
                ax.grid(True, **grid_style(grid))
            else:
                apply_grid(ax, grid, is_geo)

        if xticks or yticks:
            if is_geo or is_polar:
                log.debug(
                    "Named ticks are not applied to map axes (they need an "
                    "explicit CRS transform); skipping for %r.",
                    name,
                )
            else:
                if xticks:
                    ax.set_xticks(list(xticks))
                    ax.set_xticklabels(list(xticks.values()))
                if yticks:
                    ax.set_yticks(list(yticks))
                    ax.set_yticklabels(list(yticks.values()))


def config_style(config) -> dict:
    """The matplotlib keywords a layer or decoration config carries.

    A v2 config declares them under ``style``; a v1 config leaves them as the
    keys it does not declare.
    """
    if "style" in type(config).model_fields:
        return dict(config.style or {})
    return dict(getattr(config, "model_extra", None) or {})
