"""``plots:`` — what to draw."""

from typing import Annotated, Any, Literal, Union

import pandas as pd
from pydantic import BaseModel, Field, field_validator, model_validator

from ClimateGraph.plot.axes import (
    FIGURE_KWARGS,
    SAVEFIG_KWARGS,
    AngularSpec,
    GridConfig,
)
from ClimateGraph.plot.decorator import Decorator
from ClimateGraph.plot.primitive import Primitive
from ClimateGraph.utils.general_utils import (
    CRSEnum,
    ProjectionEnum,
    TimeBucket,
    Timestep,
    TimeUnitEnum,
)
from ClimateGraph.utils.plot_utils import unknown_tokens

from ._common import STRICT, Interval, Length, ReduceSpec, Unit, check_reduce

# Tokens a v2 title or filename may reference.
TOKENS = ["site", "source", "var", "when", "where"]

# Axes `per` may open figures over.
PerAxis = Literal["site", "var", "where", "when"]

STYLE_KEYS = sorted(FIGURE_KWARGS | SAVEFIG_KWARGS)


def _as_list(value):
    return [value] if isinstance(value, str) else value


class MatchConfig(BaseModel):
    """How the sources of a ``compare`` are put on one support."""

    model_config = STRICT

    radius: Length | None = None
    """Search radius: metres, or a quantity such as ``"10 km"``. None derives it."""
    method: Literal["nearest", "gaussian"] = "nearest"
    dt: str | None = None
    """Time tolerance for an Obs support, a pandas timedelta such as ``"30min"``."""
    onto: str | None = None
    """The source whose places are the support, overriding the rule. It need
    not be drawn: ``compare: [CHIMERE]`` with ``onto: DMC`` samples CHIMERE at
    DMC's stations."""
    cosample: bool = True
    support: Literal["common", "own"] = "common"
    """``own`` draws each source over its own space, with no common support:
    a non-co-sampled comparison, marked as such in the figure."""

    @field_validator("dt")
    @classmethod
    def _check_dt(cls, v):
        if v is not None:
            try:
                pd.Timedelta(v)
            except ValueError as err:
                raise ValueError(f"{v!r} is not a time tolerance ({err})") from err
        return v

    @model_validator(mode="after")
    def _own_has_no_support_to_name(self):
        if self.support == "own" and self.onto is not None:
            raise ValueError(
                "support: own leaves every source on its own places, so it takes no onto."
            )
        return self


class StrictGrid(GridConfig):
    """``grid:`` with unknown keys refused."""

    model_config = STRICT


class PlotBase(BaseModel):
    """Fields every plot type takes."""

    model_config = STRICT

    vars: list[str] | dict[str, Unit] | None = None
    where: str | list[str] | None = None
    when: Interval | list[Interval] | None = None
    per: list[PerAxis] = Field(default_factory=list)
    reduce: ReduceSpec | None = None
    title: str | None = None
    filename: str | None = None
    xlabel: str | None = None
    ylabel: str | None = None
    colorbar_label: str | None = None
    grid: StrictGrid | None = None
    xticks: dict[float, str] | None = None
    yticks: dict[float, str] | None = None
    style: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _style_keys_go_under_style(cls, data):
        """Point a matplotlib key written at plot level at ``style:``."""
        if isinstance(data, dict):
            misplaced = sorted(
                k for k in data if k in STYLE_KEYS and k not in cls.model_fields
            )
            if misplaced:
                raise ValueError(
                    f"{misplaced} go to matplotlib, so they belong under style: "
                    f"{{{', '.join(f'{k}: ...' for k in misplaced)}}}."
                )
        return data

    @field_validator("vars", "where", mode="before")
    @classmethod
    def _wrap(cls, v):
        return _as_list(v)

    @field_validator("grid", mode="before")
    @classmethod
    def _coerce_grid(cls, v):
        """``grid: true``, ``grid: false`` and ``grid: 12`` shorthands, as in v1."""
        if isinstance(v, bool):
            return {"x": "ticks", "y": "ticks"} if v else None
        if isinstance(v, int):
            return {"x": v, "y": v}
        return v

    @field_validator("style")
    @classmethod
    def _known_style(cls, v):
        unknown = sorted(set(v) - set(STYLE_KEYS))
        if unknown:
            raise ValueError(
                f"style keys {unknown} are not figure or savefig options {STYLE_KEYS}."
            )
        return v

    @field_validator("reduce")
    @classmethod
    def _check_reduce(cls, v):
        return check_reduce(v, allow_rest=True)

    @field_validator("per")
    @classmethod
    def _unique(cls, v):
        if len(set(v)) != len(v):
            raise ValueError(f"per lists an axis twice: {v}.")
        return v

    @model_validator(mode="after")
    def _check_templates(self):
        for field in ("title", "filename"):
            template = getattr(self, field)
            if template is None:
                continue
            try:
                unknown = unknown_tokens(template, TOKENS)
            except ValueError as err:
                raise ValueError(
                    f"{field} {template!r} is not a usable template ({err})."
                ) from err
            if unknown:
                raise ValueError(
                    f"{field} references unknown token(s) {unknown}. Available: {TOKENS}."
                )
        return self

    def plot_sources(self) -> list[str]:
        """The sources this plot draws, in order."""
        return []

    def support_source(self) -> str | None:
        """The source named as the support by ``match.onto``, if any."""
        match = getattr(self, "match", None)
        return match.onto if match is not None else None


class Comparing(PlotBase):
    """A plot that puts its sources on one support."""

    compare: list[str] = Field(min_length=1)
    match: MatchConfig | None = None

    @field_validator("compare", mode="before")
    @classmethod
    def _wrap_compare(cls, v):
        return _as_list(v)

    def plot_sources(self) -> list[str]:
        return list(self.compare)


class TimeSeriesPlot(Comparing):
    type: Literal["timeseries", "ts", "time-series"]
    timestep: Timestep | None = None


class ScatterPlot(Comparing):
    type: Literal["scatter", "sc"]
    dimension: str = "time"
    timestep: Timestep | None = None

    @field_validator("compare")
    @classmethod
    def _exactly_two(cls, v):
        if len(v) != 2:
            raise ValueError("scatter compares exactly two sources: [x axis, y axis].")
        return v


class TimeCyclePlot(Comparing):
    type: Literal["timecycle", "time cycle", "cycle"]
    timestep: Timestep | None = None
    time_buckets: TimeBucket = TimeUnitEnum.day

    @model_validator(mode="after")
    def _timestep_vs_bucket(self):
        if self.timestep is not None and self.timestep.hours > self.time_buckets.hours:
            raise ValueError(
                f"timestep {self.timestep.value!r} is coarser than time_buckets "
                f"{self.time_buckets.value!r}; the spread bands would be meaningless."
            )
        return self


class MapFields(PlotBase):
    """What both map types share."""

    levels: int = 10
    crs: CRSEnum | None = None
    coastlines: bool = True
    borders: bool = True
    cmap: str = "viridis"
    bbox: list[float] | None = None
    padding: float = 0.05
    drop_nans: bool = False

    @field_validator("bbox")
    @classmethod
    def _four(cls, v):
        if v is not None and len(v) != 4:
            raise ValueError("bbox is [lon_min, lat_min, lon_max, lat_max].")
        return v


class SpatialMapPlot(MapFields):
    type: Literal["spatial-map", "spatialmap", "map", "sm"]
    source: str
    markersize: float = 40.0

    def plot_sources(self) -> list[str]:
        return [self.source]


class SpatialOverlayPlot(MapFields):
    type: Literal["spatial-overlay", "spatialoverlay", "so"]
    sources: list[str]
    """``[grid drawn as a field, stations drawn on top]``."""

    @field_validator("sources")
    @classmethod
    def _two(cls, v):
        if len(v) != 2:
            raise ValueError("spatial-overlay takes two sources: [grid, stations].")
        return v

    def plot_sources(self) -> list[str]:
        return list(self.sources)


# ---- layers and decorations of a custom plot ------------------------------


class _LayerFields(BaseModel):
    """v2 spelling of the fields every layer and decoration shares."""

    model_config = STRICT

    dataset: str | None = Field(default=None, validation_alias="source")
    dim_reduce: ReduceSpec | None = Field(default=None, validation_alias="reduce")
    style: dict[str, Any] = Field(default_factory=dict)

    @field_validator("dim_reduce")
    @classmethod
    def _check_reduce(cls, v):
        return check_reduce(v, allow_rest=True)

    @property
    def source(self) -> str | None:
        return self.dataset


class _LayerChecks(_LayerFields):
    @model_validator(mode="after")
    def _check_dataset_is_resolvable(self):
        """Every variable this layer draws must come from a named source."""
        roles = Primitive.get_primitive_class(self.type).required_vars(self)
        unresolved = sorted(role for role, ref in roles.items() if ref[0] is None)
        if unresolved:
            raise ValueError(
                f"{self.type!r} layer: role(s) {unresolved} name no source. Set "
                "'source:' on the layer or qualify them as 'SOURCE::VAR'."
            )
        if not roles and self.dataset is None:
            raise ValueError(
                f"{self.type!r} layer needs a 'source:', or a var written as 'SOURCE::VAR'."
            )
        return self


class _DecorationChecks(_LayerFields):
    @model_validator(mode="after")
    def _check_statistics_have_data(self):
        """A computed position needs a source to compute it from."""
        if self.dataset is not None or not hasattr(self, "at"):
            return self
        positions = self.at if isinstance(self.at, list) else [self.at]
        computed = sorted({a.value for a in positions if hasattr(a, "value")})
        if computed:
            raise ValueError(
                f"{self.type!r} decoration: {computed} are statistics of the data, "
                "so it needs a 'source'. A fixed numeric 'at' does not."
            )
        return self


def _strict_subclass(config_cls: type[BaseModel], checks: type[BaseModel], suffix: str):
    """A primitive's or decoration's config, with the v2 spelling and no extras."""
    name = config_cls.__name__.removesuffix("Config") + suffix
    return type(
        name, (checks, config_cls), {"__module__": __name__, "model_config": STRICT}
    )


def _union(registry: dict, checks, suffix):
    configs = {
        c.config for c in registry.values() if getattr(c, "config", None) is not None
    }
    strict = [
        _strict_subclass(c, checks, suffix)
        for c in sorted(configs, key=lambda c: c.__name__)
    ]
    return Annotated[Union[tuple(strict)], Field(discriminator="type")]  # noqa: UP007


LayerModel = _union(Primitive.registry, _LayerChecks, "Layer")
DecorationModel = _union(Decorator.registry, _DecorationChecks, "Decoration")


class CustomPlot(PlotBase):
    type: Literal["custom"]
    compare: list[str] | None = None
    match: MatchConfig | None = None
    projection: ProjectionEnum = ProjectionEnum.rectilinear
    angular: AngularSpec | None = None
    timestep: Timestep | None = None
    layers: list[LayerModel] = Field(min_length=1)
    decorations: list[DecorationModel] = Field(default_factory=list)

    @field_validator("compare", mode="before")
    @classmethod
    def _wrap_compare(cls, v):
        return _as_list(v)

    @model_validator(mode="after")
    def _check(self):
        if self.match is not None and self.compare is None:
            raise ValueError(
                "match says how compared sources meet, so it needs compare."
            )
        if self.angular is not None and self.projection is not ProjectionEnum.polar:
            raise ValueError(
                "angular describes a polar plot's angle, so it needs projection: polar."
            )
        for layer in self.layers:
            needs = layer.requires_projection
            if needs is not None and self.projection.value != needs:
                raise ValueError(
                    f"{layer.type!r} layer draws on {needs} axes; set projection: {needs}."
                )
        if self.vars is None:
            unscoped = [
                layer.type
                for layer in self.layers
                if layer.var is None
                and not Primitive.get_primitive_class(layer.type).required_vars(layer)
            ]
            if unscoped:
                raise ValueError(
                    f"layer(s) {unscoped} set no var and the plot sets no vars."
                )
            unscoped = [
                item.type
                for item in self.decorations
                if item.dataset is not None and item.var is None
            ]
            if unscoped:
                raise ValueError(
                    f"decoration(s) {unscoped} read a source but set no var, and the "
                    "plot sets no vars."
                )
        return self

    def plot_sources(self) -> list[str]:
        names = list(self.compare or [])
        for item in [*self.layers, *self.decorations]:
            refs = {item.dataset} if item.dataset else set()
            if isinstance(item, BaseModel) and item.type in Primitive.registry:
                refs |= {
                    ref[0]
                    for ref in Primitive.get_primitive_class(item.type)
                    .required_vars(item)
                    .values()
                }
            names.extend(sorted(r for r in refs if r and r not in names))
        return names


PLOT_TYPES = (
    TimeSeriesPlot,
    ScatterPlot,
    TimeCyclePlot,
    SpatialMapPlot,
    SpatialOverlayPlot,
    CustomPlot,
)
PlotModel = Annotated[Union[PLOT_TYPES], Field(discriminator="type")]  # noqa: UP007


def plot_field_names() -> set[str]:
    """Every key some plot type accepts, which is what ``plots.defaults`` may set."""
    names: set[str] = set()
    for cls in PLOT_TYPES:
        for field_name, info in cls.model_fields.items():
            names.add(
                info.validation_alias
                if isinstance(info.validation_alias, str)
                else field_name
            )
    return names
