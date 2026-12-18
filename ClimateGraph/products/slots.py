"""The combinations a plot opens figures over.

As in v1, every axis with more than one value opens figures (several ``vars``,
a list of ``when`` or of ``where``), and ``per`` adds axes, mostly ``site``.
Stations are only known once read, so ``site`` opens when the plan runs.
"""

from __future__ import annotations

from ClimateGraph.config.model import ConfigFile
from ClimateGraph.config.plots import CustomPlot


def plot_vars(cfg: ConfigFile, plot) -> list[str | None]:
    """The variables a plot opens figures over."""
    if isinstance(plot, CustomPlot):
        return list(plot.vars) if plot.vars else [None]
    return cfg.plot_vars(plot)


def static_slots(cfg: ConfigFile, plot) -> list[dict]:
    """Every combination of ``var``, ``when`` and ``where`` a plot draws."""
    whens = plot.when if isinstance(plot.when, list) else [plot.when]
    wheres = plot.where if isinstance(plot.where, list) else [plot.where]
    return [
        {"var": var, "when": when, "where": where}
        for when in whens
        for where in wheres
        for var in plot_vars(cfg, plot)
    ]


def active_axes(cfg: ConfigFile, plot) -> list[str]:
    """The axes that tell a plot's figures apart."""
    counts = {
        "var": len(plot_vars(cfg, plot)),
        "when": len(plot.when) if isinstance(plot.when, list) else 1,
        "where": len(plot.where) if isinstance(plot.where, list) else 1,
    }
    axes = [axis for axis, n in counts.items() if n > 1 or axis in plot.per]
    if "site" in plot.per:
        axes.append("site")
    return axes
