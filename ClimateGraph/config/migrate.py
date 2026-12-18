"""Translating a v1 control file into v2.

The translation keeps what a run draws: an explicit ``match.radius`` where v1
used its 50 km default, paths rewritten to mean the same file from the new
file's folder, and keys v1 silently ignored dropped with a warning. Anything
v2 cannot say is listed, and the translation fails.
"""

import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ClimateGraph.plot.axes import FIGURE_KWARGS, SAVEFIG_KWARGS
from ClimateGraph.plot.decorator import Decorator
from ClimateGraph.plot.primitive import Primitive
from ClimateGraph.reader import Reader

from ._common import REDUCE_METHODS
from .load import read_file

# v1 domains defaulted to this when a plot resampled.
V1_RADIUS = 50000

_COMPARING = {
    "timeseries",
    "ts",
    "time-series",
    "scatter",
    "sc",
    "timecycle",
    "time cycle",
    "cycle",
}
_MAPS = {"spatial-map", "spatialmap", "map", "sm"}
_OVERLAYS = {"spatial-overlay", "spatialoverlay", "so"}
_KEEP = (
    "timestep",
    "dimension",
    "time_buckets",
    "levels",
    "crs",
    "coastlines",
    "borders",
    "cmap",
    "bbox",
    "padding",
    "drop_nans",
    "markersize",
    "projection",
    "angular",
    "grid",
    "xticks",
    "yticks",
)
_LABELS = ("title", "xlabel", "ylabel")
_STYLE = FIGURE_KWARGS | SAVEFIG_KWARGS
# Layer fields that name a variable by its role.
_ROLES = ("lower", "upper", "u", "v", "speed", "direction", "angle", "radius")
# v1 keys whose loss changes nothing, because v1 ignored them.
_IGNORED_BY_V1 = {"reduction_method", "cache_dir", "vertical_level"}


def _plot_fields(kind: str) -> set[str]:
    """The keys a v2 plot of this type takes."""
    from .plots import PLOT_TYPES

    for cls in PLOT_TYPES:
        if kind in cls.model_fields["type"].annotation.__args__:
            return set(cls.model_fields)
    return set()


class MigrationError(ValueError):
    """A v1 file with parts v2 cannot express."""


@dataclass
class Migration:
    """The v2 dict and what the translation dropped or changed."""

    config: dict
    warnings: list[str] = field(default_factory=list)

    def dump(self) -> str:
        """The v2 file as YAML, short lists of scalars on one line."""
        return yaml.dump(
            self.config, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000
        )


class _Dumper(yaml.SafeDumper):
    """Writes a short list of scalars in flow style: ``compare: [DMC, WRF]``."""


def _represent_list(dumper: yaml.SafeDumper, data: list):
    scalars = all(isinstance(v, (str, int, float, bool)) or v is None for v in data)
    flow = scalars and len(str(data)) <= 80
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)


_Dumper.add_representer(list, _represent_list)


@dataclass
class _DomainPlan:
    """What one v1 domain becomes in a plot."""

    where: list[str] = field(default_factory=list)
    per_site: bool = False
    points_source: str | None = None
    resample_to: str | None = None
    radius: float | None = None
    method: str | None = None


class _Paths:
    """Rewrites v1 paths, relative to where v1 ran, to the v2 file's folder."""

    def __init__(self, cwd: Path, dest: Path):
        self.cwd = Path(cwd).resolve()
        self.dest = Path(dest).resolve()

    def __call__(self, value):
        if isinstance(value, list):
            return [self(v) for v in value]
        if not isinstance(value, str) or "$" in value:
            return value
        expanded = os.path.expanduser(value)
        if os.path.isabs(expanded):
            return value
        absolute = os.path.normpath(self.cwd / expanded)
        relative = os.path.relpath(absolute, self.dest)
        # A path climbing far out of the new file's folder reads better absolute.
        climbs = len(Path(relative).parts) - len(Path(relative.lstrip("./")).parts)
        return absolute if relative.count("..") > 2 or climbs > 2 else relative


def migrate_file(
    path: Path | str, cwd: Path | None = None, dest: Path | None = None
) -> Migration:
    """Translate a v1 file.

    Parameters
    ----------
    path : Path | str
        The v1 control file.
    cwd : Path | None
        The folder v1 runs from, which its relative paths are relative to.
        Defaults to the current directory.
    dest : Path | None
        The folder the v2 file will live in. Defaults to ``path``'s folder.
    """
    path = Path(path)
    return migrate(read_file(path), cwd or Path.cwd(), dest or path.parent)


def migrate(v1: dict, cwd: Path, dest: Path) -> Migration:
    """Translate a parsed v1 control file.

    Raises
    ------
    MigrationError
        Listing every part v2 cannot express.
    """
    run = _Run(v1, _Paths(cwd, dest))
    config = run.translate()
    if run.problems:
        raise MigrationError("\n".join(run.problems))
    return Migration(config, run.warnings)


class _Run:
    def __init__(self, v1: dict, paths: _Paths):
        self.v1 = v1
        self.paths = paths
        self.warnings: list[str] = []
        self.problems: list[str] = []
        self.forms: dict[str, str] = {}

    # ---- top level ---------------------------------------------------------

    def translate(self) -> dict:
        for key in self.v1:
            if str(key).startswith(".") or key in (
                "analysis",
                "data",
                "domains",
                "plots",
            ):
                continue
            self.warnings.append(f"{key}: dropped; v1 ignored it.")
        if "analysis" not in self.v1 or "data" not in self.v1:
            self.problems.append("not a v1 control file: it needs analysis: and data:.")
            return {}

        environment = self._environment(self.v1["analysis"])
        sources = {name: self._source(name, d) for name, d in self.v1["data"].items()}
        plans, where, points = self._domains(self.v1.get("domains") or {})
        sources.update(points)
        variables, units = self._catalog(self.v1.get("plots") or {})
        plots = {
            name: self._plot(name, plot, plans, units)
            for name, plot in (self.v1.get("plots") or {}).items()
        }
        self._station_paths(sources, where, plots)
        self._hoist_figure(environment, plots)
        if len(plots) > 1:
            plots = self._hoist_defaults(plots)

        out = {"environment": environment}
        if variables:
            out["variables"] = variables
        out["sources"] = sources
        if where:
            out["where"] = where
        if plots:
            out["plots"] = plots
        return out

    def _environment(self, analysis: dict) -> dict:
        env = {"output": self.paths(analysis.get("output_path"))}
        if analysis.get("debug"):
            env["log"] = "debug"
        elif analysis.get("verbose"):
            env["log"] = "verbose"
        if analysis.get("workers"):
            env["workers"] = analysis["workers"]
        return env

    # ---- sources -----------------------------------------------------------

    def _source(self, name: str, data: dict) -> dict:
        reader_name = data.get("reader")
        try:
            reader = Reader.lookup(reader_name)
        except ValueError as err:
            self.problems.append(f"data.{name}: {err}")
            return {}
        self.forms[name] = (
            "grid" if reader.topology.lower() == "regulargrid" else "points"
        )
        out = {"reader": reader_name, "path": self.paths(data.get("path"))}
        vars_ = data.get("vars")
        if isinstance(vars_, dict):
            out["vars"] = {
                canon: self._short_var(spec or {}) for canon, spec in vars_.items()
            }
        elif vars_ is not None:
            out["vars"] = vars_

        options = set(reader.Options.model_fields)
        read: dict = {}
        if data.get("load_mode", "safe") != "safe":
            read["load_mode"] = data["load_mode"]
        if data.get("save_to"):
            read["save_to"] = self.paths(data["save_to"])
        declared = {
            "topology",
            "reader",
            "path",
            "vars",
            "crs",
            "load_mode",
            "save_to",
            "metadata",
            "station_key",
            "station_name",
        }
        for key, value in data.items():
            if key in declared:
                continue
            if key == "dim_reduce":
                out["reduce"] = self._reduce(value, f"data.{name}.dim_reduce")
            elif key == "engine":
                read["open_engine"] = value
            elif key in options:
                read[key] = value
            elif key in _IGNORED_BY_V1:
                self.warnings.append(f"data.{name}.{key}: dropped; v1 ignored it.")
            else:
                self.warnings.append(
                    f"data.{name}.{key}: dropped; v1 passed it to the reader, which did not read it."
                )

        if data.get("metadata") is not None:
            if reader.sites_table:
                sites = {"table": self.paths(data["metadata"])}
                if data.get("station_key"):
                    sites["key"] = data["station_key"]
                if data.get("station_name"):
                    sites["id"] = data["station_name"]
                out["sites"] = sites
            else:
                self.warnings.append(
                    f"data.{name}.metadata: dropped; reader {reader_name!r} does not read a station table."
                )
        if read:
            out["read"] = read
        order = ("reader", "path", "sites", "vars", "reduce", "read")
        return {k: out[k] for k in order if k in out}

    def _short_var(self, spec: dict) -> str | dict:
        name, unit, operation = (
            spec.get("name"),
            spec.get("unit"),
            spec.get("operation"),
        )
        writable = all(
            v is None or ("[" not in str(v) and "]" not in str(v))
            for v in (name, unit, operation)
        )
        if (
            writable
            and name is not None
            and operation is None
            and not str(name).startswith("=")
        ):
            return f"{name} [{unit}]" if unit else str(name)
        if writable and name is None and operation is not None:
            return f"= {operation} [{unit}]" if unit else f"= {operation}"
        return {
            k: v
            for k, v in (("name", name), ("unit", unit), ("operation", operation))
            if v is not None
        }

    def _reduce(self, spec: dict, where: str) -> dict:
        out = {}
        for dim, entry in (spec or {}).items():
            if isinstance(entry, str):
                if entry not in REDUCE_METHODS:
                    self.problems.append(
                        f"{where}.{dim}: {entry!r} is not a reduction."
                    )
                out[dim] = entry
                continue
            method = (entry or {}).get("method")
            if method in ("isel", "sel"):
                value = entry.get("value", 0 if method == "isel" else None)
                out[dim] = {method: value}
            elif method in REDUCE_METHODS:
                out[dim] = method
            elif method is None:
                self.warnings.append(
                    f"{where}.{dim}: {entry!r} names no method; v1 took the mean, and so does the translation."
                )
                out[dim] = "mean"
            else:
                self.problems.append(f"{where}.{dim}: unknown method {method!r}.")
        return out

    # ---- domains -----------------------------------------------------------

    def _domains(self, domains: dict):
        plans: dict[str, _DomainPlan] = {}
        where: dict[str, dict] = {}
        points: dict[str, dict] = {}
        for name, d in domains.items():
            kind = d.get("type")
            plan = _DomainPlan(resample_to=d.get("resample_to"))
            if plan.resample_to is not None or kind in ("points", "pts"):
                plan.radius = d.get("radius_of_influence", V1_RADIUS)
                kwargs = d.get("engine_kwargs") or {}
                plan.method = kwargs.get("method")
                extra = sorted(set(kwargs) - {"method"})
                if extra:
                    self.problems.append(
                        f"domains.{name}.engine_kwargs: {extra} have no v2 equivalent."
                    )
            if kind in ("attribute", "attr"):
                field_name, value = d.get("field_name"), d.get("field_value")
                values = value if isinstance(value, list) else [value]
                if d.get("one_for_each") and isinstance(value, list):
                    if field_name == "site":
                        where[name] = {"sites": values}
                        plan.where, plan.per_site = [name], True
                    else:
                        for v in values:
                            where[f"{name}__{v}"] = {"sites": {field_name: v}}
                            plan.where.append(f"{name}__{v}")
                elif field_name == "site":
                    where[name] = {"sites": values}
                    plan.where = [name]
                else:
                    where[name] = {"sites": {field_name: value}}
                    plan.where = [name]
            elif kind in ("polygon", "poly"):
                where[name] = {"polygon": d.get("vertex")}
                plan.where = [name]
            elif kind == "all":
                pass
            elif kind in ("points", "pts"):
                points[name] = {"points": self._points(d)}
                self.forms[name] = "points"
                plan.points_source = name
                plan.per_site = bool(d.get("one_for_each"))
                plan.resample_to = None
            elif kind in ("shapefile", "shp"):
                self.problems.append(
                    f"domains.{name}: v1 compared field_value against the region's index "
                    "in the shapefile; v2 matches a named column. Write where."
                    f"{name}: {{shapefile: {{path, field, value}}}} by hand."
                )
            else:
                self.problems.append(f"domains.{name}: unknown type {kind!r}.")
            plans[name] = plan
        return plans, where, points

    def _points(self, d: dict):
        if d.get("points") is not None:
            return d["points"]
        columns = {
            k: d[f"{k}_col"]
            for k in ("name", "lat", "lon")
            if d.get(f"{k}_col")
            not in (None, {"name": "name", "lat": "latitude", "lon": "longitude"}[k])
        }
        table = self.paths(d.get("path"))
        return {"table": table, **columns} if columns else table

    # ---- catalog -------------------------------------------------------------

    def _catalog(self, plots: dict):
        seen: dict[str, list] = {}
        for plot in plots.values():
            vars_ = plot.get("vars")
            if isinstance(vars_, str):
                vars_ = [vars_]
            if isinstance(vars_, dict):
                for var, unit in vars_.items():
                    seen.setdefault(var, []).append(unit)
            elif isinstance(vars_, list):
                for var in vars_:
                    seen.setdefault(var, []).append(None)
            for layer in [
                *(plot.get("subplots") or []),
                *(plot.get("decorations") or []),
            ]:
                unit = layer.get("unit")
                for key in ("var", *_ROLES):
                    ref = layer.get(key)
                    if isinstance(ref, str):
                        seen.setdefault(ref.split("::", 1)[-1], []).append(
                            unit if key == "var" else None
                        )
        variables, units = {}, {}
        for var, found in seen.items():
            named = [u for u in found if u is not None]
            unit = Counter(named).most_common(1)[0][0] if named else None
            units[var] = unit
            variables[var] = unit
            if len(set(named)) > 1:
                self.warnings.append(
                    f"variable {var!r} is drawn in {sorted(set(named))}; variables: takes {unit!r} and the other plots keep their own."
                )
        return variables, units

    # ---- plots ---------------------------------------------------------------

    def _plot(self, name: str, plot: dict, plans: dict, units: dict) -> dict:
        kind = plot.get("type")
        out: dict = {"type": kind}
        refs = plot.get("domains") or []
        refs = [refs] if isinstance(refs, str) else refs
        missing = [r for r in refs if r not in plans]
        if missing:
            self.problems.append(f"plots.{name}.domains: unknown {missing}.")
            return out
        domain_plans = [plans[r] for r in refs]

        sources = self._plot_sources(name, kind, plot, out)
        self._apply_domains(name, kind, out, sources, domain_plans)

        if plot.get("time") is not None:
            out["when"] = plot["time"]
        vars_ = plot.get("vars")
        if isinstance(vars_, str):
            vars_ = [vars_]
        if isinstance(vars_, dict):
            overrides = {v: u for v, u in vars_.items() if u != units.get(v)}
            out["vars"] = (
                {
                    **{
                        v: units[v]
                        for v in vars_
                        if v not in overrides and units.get(v)
                    },
                    **overrides,
                }
                if overrides
                else list(vars_)
            )
        elif isinstance(vars_, list):
            out["vars"] = list(vars_)
            converted = sorted(v for v in vars_ if units.get(v))
            if converted:
                self.warnings.append(
                    f"plots.{name}: v1 drew {converted} in their native unit; v2 "
                    "converts them to the unit in variables:."
                )
        allowed = _plot_fields(kind)
        for key in _KEEP:
            if key not in plot:
                continue
            if key in allowed:
                out[key] = plot[key]
            else:
                self.warnings.append(
                    f"plots.{name}.{key}: dropped; a {kind} plot has no {key}, so v1 ignored it."
                )
        if plot.get("dim_reduce"):
            out["reduce"] = self._reduce(plot["dim_reduce"], f"plots.{name}.dim_reduce")
        per_site = any(p.per_site for p in domain_plans)
        for key in (*_LABELS, "filename"):
            if key in plot:
                out[key] = self._template(plot[key], per_site)
        style = {}
        known = {
            "type",
            "data",
            "base",
            "superposed",
            "domains",
            "time",
            "vars",
            "dim_reduce",
            "subplots",
            "decorations",
            "filename",
            *_KEEP,
            *_LABELS,
        }
        for key, value in plot.items():
            if key in known:
                continue
            if key in _STYLE:
                style[key] = value
            elif key in _IGNORED_BY_V1:
                continue
            else:
                self.warnings.append(f"plots.{name}.{key}: dropped; v1 ignored it.")
        if style:
            out["style"] = style
        if kind == "custom":
            out["layers"] = [
                self._item(name, item, Primitive) for item in plot.get("subplots") or []
            ]
            if plot.get("decorations"):
                out["decorations"] = [
                    self._item(name, item, Decorator) for item in plot["decorations"]
                ]
        return out

    def _plot_sources(self, name, kind, plot, out) -> list[str]:
        if kind in _COMPARING:
            data = plot.get("data")
            data = [data] if isinstance(data, str) else list(data or [])
            if not data:
                self.problems.append(
                    f"plots.{name}: no data: to draw (v1 requires it too)."
                )
            out["compare"] = data
            return data
        if kind in _MAPS:
            out["source"] = plot.get("data")
            return [plot.get("data")]
        if kind in _OVERLAYS:
            out["sources"] = [plot.get("base"), plot.get("superposed")]
            return out["sources"]
        if kind == "custom":
            names = []
            for item in [
                *(plot.get("subplots") or []),
                *(plot.get("decorations") or []),
            ]:
                refs = [item.get("dataset")] + [
                    v.split("::", 1)[0]
                    for v in item.values()
                    if isinstance(v, str) and "::" in v
                ]
                names.extend(r for r in refs if r and r not in names)
            return names
        self.problems.append(f"plots.{name}: unknown type {kind!r}.")
        return []

    def _apply_domains(self, name, kind, out, sources, plans) -> None:
        resampled = any(p.resample_to or p.points_source for p in plans)
        if kind in _COMPARING and len(sources) > 1 and not resampled:
            out["match"] = {"support": "own"}
            self.warnings.append(
                f"plots.{name}: v1 averaged each source over its own space; translated "
                "as match: {support: own}, a non-co-sampled comparison."
            )
        if not plans:
            return
        where = [w for p in plans for w in p.where]
        if where:
            out["where"] = where if len(where) > 1 else where[0]
        if any(p.per_site for p in plans):
            out["per"] = ["site"]
        resamples = {
            (p.resample_to, p.points_source, p.radius, p.method)
            for p in plans
            if p.resample_to or p.points_source
        }
        if not resamples:
            return
        if len(resamples) > 1:
            self.problems.append(
                f"plots.{name}.domains: they resample differently ({sorted(map(str, resamples))}); split the plot."
            )
            return
        target, points_source, radius, method = resamples.pop()
        if kind in _MAPS or kind in _OVERLAYS:
            self.problems.append(
                f"plots.{name}: a map drawn on another source's geometry has no v2 form; v2 maps draw each source on its own."
            )
            return
        if kind == "custom":
            out["compare"] = list(sources)
        compare = out["compare"]
        # v1 never co-sampled; v2 does by default.
        match: dict = {"radius": radius, "cosample": False}
        if method:
            match["method"] = method
        if points_source is not None:
            compare.insert(0, points_source)
            match["onto"] = points_source
        elif target not in compare:
            match["onto"] = target
        else:
            points = [s for s in compare if self.forms.get(s) == "points"]
            if points != [target]:
                match["onto"] = target
        out["match"] = match
        order = ["type", "compare", "match"]
        out_items = {k: out[k] for k in order if k in out}
        out_items.update({k: v for k, v in out.items() if k not in out_items})
        out.clear()
        out.update(out_items)

    def _item(self, plot_name: str, item: dict, family) -> dict:
        kind = item.get("type")
        if not family.check_class(kind):
            self.problems.append(
                f"plots.{plot_name}: unknown {family.__name__.lower()} type {kind!r}."
            )
            return dict(item)
        fields = set(family.get_class(kind).config.model_fields)
        out, style = {}, {}
        for key, value in item.items():
            if key == "dataset":
                out["source"] = value
            elif key == "time":
                out["when"] = value
            elif key == "dim_reduce":
                out["reduce"] = self._reduce(
                    value, f"plots.{plot_name}.{kind}.dim_reduce"
                )
            elif key in fields:
                out[key] = value
            elif key in _IGNORED_BY_V1:
                continue
            else:
                style[key] = value
        if style:
            out["style"] = style
        return out

    def _template(self, template, per_site: bool):
        if not isinstance(template, str):
            return template
        domain = "{site}" if per_site else "{where}"
        return (
            template.replace("{time}", "{when}")
            .replace("{domain_key}", domain)
            .replace("{domain}", domain)
        )

    # ---- tidying -------------------------------------------------------------

    def _station_paths(self, sources: dict, where: dict, plots: dict) -> None:
        """Write a station-per-file list as ``{site}`` when every plot selects exactly those stations."""
        for name, source in sources.items():
            paths = source.get("path")
            if not isinstance(paths, list) or source.get("reader", "").lower() not in (
                "station-per-file",
                "stationperfilereader",
            ):
                continue
            folders = {os.path.dirname(p) for p in paths}
            suffixes = {os.path.splitext(p)[1] for p in paths}
            if (
                len(folders) != 1
                or len(suffixes) != 1
                or any(c in p for p in paths for c in "*?[{")
            ):
                continue
            stems = sorted(os.path.splitext(os.path.basename(p))[0] for p in paths)
            using = [p for p in plots.values() if name in (p.get("compare") or [])]
            if not using:
                continue
            ok = True
            for plot in using:
                entries = plot.get("where")
                entries = [entries] if isinstance(entries, str) else entries or []
                lists = [
                    where[e].get("sites")
                    for e in entries
                    if isinstance(where.get(e, {}).get("sites"), list)
                ]
                if len(lists) != 1 or sorted(str(v) for v in lists[0]) != stems:
                    ok = False
            if ok:
                (folder,), (suffix,) = folders, suffixes
                source["path"] = os.path.join(folder, "{site}" + suffix)

    def _hoist_figure(self, environment: dict, plots: dict) -> None:
        """Move a ``format``/``dpi`` every plot shares into ``environment.figure``."""
        figure = {}
        for key in ("format", "dpi"):
            values = [p.get("style", {}).get(key) for p in plots.values()]
            if (
                plots
                and all(v is not None for v in values)
                and len(set(map(str, values))) == 1
            ):
                figure[key] = values[0]
                for p in plots.values():
                    p["style"].pop(key)
                    if not p["style"]:
                        p.pop("style")
        if figure:
            environment["figure"] = figure

    def _hoist_defaults(self, plots: dict) -> dict:
        """Move keys every plot sets to the same value into ``plots.defaults``."""
        first = next(iter(plots.values()))
        shared = {
            k: v
            for k, v in first.items()
            if all(k in p and p[k] == v for p in plots.values())
        }
        if not shared:
            return plots
        out = {"defaults": shared}
        for name, plot in plots.items():
            out[name] = {k: v for k, v in plot.items() if k not in shared}
        return out
