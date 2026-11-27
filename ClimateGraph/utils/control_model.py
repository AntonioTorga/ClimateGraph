"""Pydantic control file model.

Pydantic models for every block of a control file, composed by
:class:`ControlFile`. Each model carries the checks that belong to it, and
``ControlFile`` carries the ones that do consistency checks between blocks

The plot and domain schemas are not written here: they are assembled at import
time from the abstract class registry.
"""

from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ClimateGraph.data import Data
from ClimateGraph.domain import Domain
from ClimateGraph.plot import Plot
from ClimateGraph.reader import Reader
from ClimateGraph.utils.config_utils import (
    DATASET_REF_FIELDS,
    declared_var_names,
    plot_var_names,
    referenced_datasets,
    subplot_role_refs,
)
from ClimateGraph.utils.general_utils import CRSEnum, manage_path


class AnalysisModel(BaseModel):
    """The ``analysis`` block: run-scoped settings.

    Forbids extra keys, so a misspelled setting here is an error rather than a
    silent no-op.
    """

    model_config = ConfigDict(extra="forbid")
    output_path: Path
    debug: bool = Field(default=False)
    # Per-stage detail on stdout. ``debug`` implies it and also stops splitting
    # the streams, so a trace reads in order.
    verbose: bool = Field(default=False)
    workers: int | None = Field(default=None, ge=1)

    @field_validator("output_path")
    @classmethod
    def val_output_path(cls, v: Path):
        """Resolve the output path, creating the directory if it does not exist."""
        v = v.resolve()
        if not v.exists():
            v.mkdir(parents=True)
        return v


PlotModel = Plot.build_config_union()
DomainModel = Domain.build_config_union()


class VarModel(BaseModel):
    """One entry of a dataset's ``vars`` mapping.

    Carries the file-native name to rename from, a pint unit enabling conversion
    at plot time, and arithmetic applied at read time. Forbids extra keys.
    """

    model_config = ConfigDict(extra="forbid")
    # Optional: the file-native name to rename from. A composed variable (one
    # built purely from others via `operation`) has no file name and omits it.
    name: str | None = Field(default=None)
    # Optional: without a unit the variable is left as-is (no conversion) and
    # plot labels omit the unit. Provide it to enable pint unit conversion.
    unit: str | None = Field(default=None)
    # Optional arithmetic applied at reader time. May reference the variable's
    # own file data (`x`) and other base variables by their canonical name, to
    # transform units or compose a new variable. See dataset_utils.apply_operation.
    operation: str | None = Field(default=None)

    @model_validator(mode="after")
    def check_name_or_operation(self):
        """Require a ``name``, an ``operation``, or both."""
        if self.name is None and self.operation is None:
            raise ValueError(
                "a variable must declare a 'name' (read from the file) and/or an "
                "'operation' (composed from other variables); got neither."
            )
        return self


class DataModel(BaseModel):
    """One entry of the ``data`` block: a dataset declaration.

    The topology and the reader must be consistent — a reader is registered
    against the topology it can read. Variable names declared here are the
    handles used everywhere else in the control file.

    Extra keys are allowed: anything unrecognised is forwarded to the reader as
    a keyword argument, so reader-specific options need no schema change here.
    """

    model_config = ConfigDict(extra="allow")

    topology: str
    reader: str
    path: Path | list[Path]
    # A dict maps user-facing names to {name, unit, operation}; a list[str]
    # selects file-native names; None keeps every variable under its own name.
    vars: dict[str, VarModel] | list[str] | None = Field(default=None)
    crs: CRSEnum = Field(default=CRSEnum.platecarree)
    load_mode: Literal["safe", "unsafe"] = Field(default="safe")
    # Falls back to analysis.output_path/.cache/ when unset. Only
    # Reader._resolve_paths consumes it; local-only readers ignore it.
    cache_dir: Path | None = Field(default=None)
    # Where Reader._save writes the processed dataset, as a NetCDF file path.
    save_to: Path | None = Field(default=None)
    # Station sidecar, for the point-surface CSV readers. Declared rather than
    # left to `extra` so a misspelling is a config error, not a silent
    # fallback to the reader's default.
    metadata: Path | None = Field(default=None)
    # The sidecar column holding the station id the data is keyed by.
    # None keeps the reader's `default_station_key`.
    station_key: str | None = Field(default=None)
    # The sidecar column holding each station's display name, used for figure
    # titles and filenames. None leaves figures named by the station id.
    station_name: str | None = Field(default=None)

    @field_validator("topology")
    @classmethod
    def val_data_topology(cls, v: str):
        """Check the topology is one the Data registry knows."""
        if not Data.check_topology_type(v):
            raise ValueError(
                f"Topology type {v} not listed as possible data type.\nPossible data types are: {list(Data.registry.keys())}"
            )
        return v

    @field_validator("path")
    @classmethod
    def val_file_path(cls, v):
        """Expand the path or glob and require it to match at least one file."""
        path = manage_path(v)
        if not path:
            raise ValueError(f"No files found for path {v}")
        return path

    @field_validator("save_to")
    @classmethod
    def val_save_to(cls, v: Path | None):
        """Require ``save_to`` to name a NetCDF file rather than a directory."""
        # fail at check time for save_to argument
        if v is None:
            return v
        if v.is_dir() or v.suffix.lower() not in Reader.netcdf_suffixes:
            raise ValueError(
                f"save_to must be an exact NetCDF file path "
                f"(one of {Reader.netcdf_suffixes}); got {v!r}."
            )
        return v

    @model_validator(mode="after")
    def check_type_and_subtype_are_consistent(self):
        """Check the reader is registered against the declared topology."""
        if not (Reader.check_reader_type(self.topology, self.reader)):
            raise ValueError(
                f"Topology {self.topology} doesn't have reader of type {self.reader}."
            )
        return self


class ControlFile(BaseModel):
    """The whole control file.

    Composes the block models and performs inter block checks.
    """

    analysis: AnalysisModel
    data: dict[str, DataModel]
    domains: dict[str, DomainModel] | None = Field(default=None)
    plots: dict[str, PlotModel] | None = Field(default=None)
    # stats

    @model_validator(mode="after")
    def check_plot_domain_refs(self):
        """Check every domain a plot references is defined.

        Without this a typo fell through to the "no domain" branch and the plot
        silently rendered against the full dataset.
        """
        if not self.plots:
            return self
        known = set(self.domains or {})
        for plot_name, plot_model in self.plots.items():
            refs = getattr(plot_model, "domains", None) or []
            missing = [d for d in refs if d not in known]
            if missing:
                raise ValueError(
                    f"Plot {plot_name!r} references unknown domain(s) {missing}. "
                    f"Known domains: {sorted(known) or '(none defined)'}."
                )
        return self

    @model_validator(mode="after")
    def check_plot_var_refs(self):
        """Catch plot var names that can't resolve in a referenced dataset.

        With canonical names now optional, if vars was set then performs a check
        against it. If not it ignores and assumes you are referencing a real name in the ds.
        If mistaken a KeyError will occur at runtime.
        """
        if not self.plots:
            return self
        for plot_name, plot_model in self.plots.items():
            plot_vars = plot_var_names(getattr(plot_model, "vars", None))
            if not plot_vars:
                continue
            for ds_name in referenced_datasets(plot_model, DATASET_REF_FIELDS):
                data_model = self.data.get(ds_name)
                if data_model is None:
                    continue
                declared = declared_var_names(data_model.vars)
                if declared is None:
                    continue  # vars omitted — defer to runtime
                missing = sorted(plot_vars - declared)
                if missing:
                    raise ValueError(
                        f"Plot {plot_name!r} references variable(s) {missing} "
                        f"not declared in dataset {ds_name!r}. "
                        f"Declared vars: {sorted(declared) or '(none)'}."
                    )
        return self

    @model_validator(mode="after")
    def check_custom_subplot_var_refs(self):
        """Catch ``type: custom`` subplot var names that can't resolve.

        ``check_plot_var_refs`` equivalent for subplots. Checks that every var referenced
        exists in the target Dataset (be it specific to the subplot or at custom plot level)
        If dataset vars are not defined, could lead to a KeyError in get_vars
        """
        if not self.plots:
            return self
        for plot_name, plot_model in self.plots.items():
            subplots = getattr(plot_model, "subplots", None)
            if not subplots:
                continue
            plot_vars = plot_var_names(getattr(plot_model, "vars", None))
            for subplot in subplots:
                ds_name = getattr(subplot, "dataset", None)
                subplot_var = getattr(subplot, "var", None)
                own = {subplot_var} if subplot_var is not None else plot_vars
                # A role may name its own dataset, so each reference is
                # checked against the one it actually resolved to.
                refs = {(ds_name, v) for v in own} | subplot_role_refs(subplot)

                for dataset, var in sorted(refs, key=lambda r: (r[0] or "", r[1])):
                    data_model = self.data.get(dataset) if dataset else None
                    if data_model is None:
                        continue
                    declared = declared_var_names(data_model.vars)
                    if declared is None:
                        continue  # vars omitted — defer to runtime
                    if var not in declared:
                        raise ValueError(
                            f"Plot {plot_name!r} subplot references variable "
                            f"{var!r} not declared in dataset {dataset!r}. "
                            f"Declared vars: {sorted(declared) or '(none)'}."
                        )
        return self
