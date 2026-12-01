"""The whole v2 control file, and the checks that span its blocks."""

from pydantic import BaseModel, Field, model_validator

from ClimateGraph.plot.primitive import Primitive

from ._common import STRICT
from .environment import EnvironmentConfig
from .plots import Comparing, CustomPlot, PlotModel, SpatialOverlayPlot
from .selection import WhereConfig
from .sources import SourceConfig
from .variables import VariableEntry, variable_aggregate, variable_unit


class ConfigFile(BaseModel):
    """A v2 control file: what exists, what it means, and what to draw."""

    model_config = STRICT

    environment: EnvironmentConfig
    variables: dict[str, VariableEntry] = Field(default_factory=dict)
    sources: dict[str, SourceConfig]
    where: dict[str, WhereConfig] = Field(default_factory=dict)
    plots: dict[str, PlotModel] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check_references(self) -> "ConfigFile":
        """Every name a block uses is defined in the block it names."""
        for name, entry in self.where.items():
            if entry.clip_to is not None and entry.clip_to not in self.sources:
                raise ValueError(
                    f"where.{name}.clip_to: unknown source {entry.clip_to!r}."
                )
        for name, plot in self.plots.items():
            named = plot.plot_sources() + (
                [plot.support_source()] if plot.support_source() else []
            )
            unknown = [s for s in named if s not in self.sources]
            if unknown:
                raise ValueError(
                    f"plots.{name}: unknown source(s) {unknown}. Sources: {sorted(self.sources)}."
                )
            unknown = [w for w in plot.where or [] if w not in self.where]
            if unknown:
                raise ValueError(
                    f"plots.{name}.where: unknown entr(y/ies) {unknown}. "
                    f"Defined: {sorted(self.where) or '(none)'}."
                )
        return self

    @model_validator(mode="after")
    def _check_forms(self) -> "ConfigFile":
        """Selections and fan-outs over stations need stations to act on."""
        for name, plot in self.plots.items():
            forms = {s: self.sources[s].form for s in plot.plot_sources()}
            support = plot.support_source()
            has_points = "points" in forms.values() or (
                support is not None and self.sources[support].form == "points"
            )
            if isinstance(plot, SpatialOverlayPlot):
                grid, stations = plot.sources
                if forms[grid] != "grid" or forms[stations] != "points":
                    raise ValueError(
                        f"plots.{name}.sources: spatial-overlay takes [grid, stations]; "
                        f"got {grid!r} ({forms[grid]}) and {stations!r} ({forms[stations]})."
                    )
            if "site" in plot.per and not has_points:
                raise ValueError(
                    f"plots.{name}.per: site needs a station source in the plot."
                )
            for entry_name in plot.where or []:
                if self.where[entry_name].sites is not None and not has_points:
                    raise ValueError(
                        f"plots.{name}.where: {entry_name!r} filters stations, but the "
                        "plot has no station source."
                    )
        return self

    @model_validator(mode="after")
    def _check_vars(self) -> "ConfigFile":
        """Plotted variables are in the catalog and in the sources that draw them."""
        for name, plot in self.plots.items():
            for var, source in self._plotted(plot):
                if var not in self.variables:
                    raise ValueError(
                        f"plots.{name}: variable {var!r} is not in variables:. Add it "
                        "there (an empty entry keeps the native unit)."
                    )
                declared = self.sources[source].var_names() if source else None
                if (
                    declared is not None
                    and source
                    and self.sources[source].points is None
                    and var not in declared
                ):
                    raise ValueError(
                        f"plots.{name}: variable {var!r} is not declared in source "
                        f"{source!r} (declares {sorted(declared) or 'none'})."
                    )
            if (
                not isinstance(plot, CustomPlot)
                and plot.vars is None
                and not self.default_vars(plot)
            ):
                raise ValueError(
                    f"plots.{name}: no variable of variables: is declared by every "
                    "source it compares; list vars explicitly."
                )
        return self

    @model_validator(mode="after")
    def _check_comparisons(self) -> "ConfigFile":
        """Compared sources meet in one unit, and accumulations meet over periods."""
        for name, plot in self.plots.items():
            compared = getattr(plot, "compare", None)
            if not compared:
                continue
            plot_units = plot.vars if isinstance(plot.vars, dict) else {}
            for var in self.plot_vars(plot):
                unit = plot_units.get(var) or variable_unit(self.variables.get(var))
                if unit is None:
                    native = {
                        s: self.sources[s].native_unit(var)
                        for s in compared
                        if self.sources[s].points is None
                    }
                    if len({u for u in native.values() if u}) > 1:
                        raise ValueError(
                            f"plots.{name}: {var!r} comes in {native}; give it a unit in "
                            "variables: so the sources meet in one."
                        )
                if variable_aggregate(self.variables.get(var)) != "sum":
                    continue
                forms = {s: self.sources[s].form for s in compared}
                instants = [
                    s
                    for s in compared
                    if forms[s] == "obs" and not self.sources[s].has_periods
                ]
                if instants and "points" in forms.values():
                    raise ValueError(
                        f"plots.{name}: {var!r} accumulates, but the rows of {instants} are "
                        "instants; give their period (read: start_col/end_col), or the total "
                        "over a ±dt window would depend on dt."
                    )
        return self

    def default_vars(self, plot) -> list[str]:
        """Catalog variables every value-carrying source of the plot declares."""
        carriers = [s for s in plot.plot_sources() if self.sources[s].points is None]
        chosen = []
        for var in self.variables:
            declared = [self.sources[s].var_names() for s in carriers]
            if all(d is None or var in d for d in declared):
                chosen.append(var)
        return chosen

    def plot_vars(self, plot) -> list[str]:
        """The variables a plot draws, explicit or defaulted."""
        if plot.vars is not None:
            return list(plot.vars)
        return self.default_vars(plot)

    def _plotted(self, plot):
        """``(variable, source)`` pairs a plot draws from."""
        if isinstance(plot, CustomPlot):
            pairs = set()
            plot_vars = list(plot.vars) if plot.vars is not None else []
            for item in [*plot.layers, *plot.decorations]:
                own = [item.var] if getattr(item, "var", None) else plot_vars
                pairs |= {(v, item.dataset) for v in own if item.dataset}
                if item.type in Primitive.registry:
                    roles = Primitive.get_primitive_class(item.type).required_vars(item)
                    pairs |= {(ref[1], ref[0]) for ref in roles.values() if ref[1]}
            return sorted(pairs, key=lambda p: (p[0], p[1] or ""))
        sources = plot.compare if isinstance(plot, Comparing) else plot.plot_sources()
        return [(v, s) for v in (plot.vars or []) for s in sources]
