"""Checks that read the disk: files, station tables, and how many figures a run writes.

Kept apart from the schema, which reads nothing, so a control file can be
validated on a machine that does not have its data.
"""

import glob
import re
from dataclasses import dataclass

import geopandas as gpd

from ClimateGraph.data.stations import StationTable

from .model import ConfigFile
from .plots import CustomPlot
from .sources import PATH_FIELDS, SourceConfig

_FIELD = re.compile(r"\{(" + "|".join(PATH_FIELDS) + r")\}")


@dataclass(frozen=True)
class Issue:
    """One problem found on disk."""

    level: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper()} {self.where}: {self.message}"


def glob_pattern(path: str) -> str:
    """A path with its placeholders widened to ``*``."""
    return _FIELD.sub("*", path)


def source_paths(source: SourceConfig) -> list[str]:
    if source.path is None:
        return []
    return [source.path] if isinstance(source.path, str) else list(source.path)


def stations_of(source: SourceConfig) -> StationTable | None:
    """The stations a source's table lists; None when it has no table."""
    return StationTable.of(source)


def check_files(cfg: ConfigFile) -> list[Issue]:
    """Everything that reading the disk can show is wrong, without reading data."""
    issues: list[Issue] = []
    tables: dict[str, StationTable | None] = {}
    for name, source in cfg.sources.items():
        for path in source_paths(source):
            if not glob.glob(glob_pattern(path)):
                issues.append(
                    Issue("error", f"sources.{name}.path", f"no file matches {path!r}.")
                )
        try:
            tables[name] = stations_of(source)
        except (OSError, ValueError) as err:
            issues.append(Issue("error", f"sources.{name}", str(err)))
            tables[name] = None
            continue
        stations = tables[name]
        if stations is not None and source.sites is not None:
            duplicated = sorted({i for i in stations.ids if stations.ids.count(i) > 1})
            if duplicated:
                issues.append(
                    Issue(
                        "error",
                        f"sources.{name}.sites.id",
                        f"names more than one station: {duplicated}.",
                    )
                )

    for name, entry in cfg.where.items():
        if entry.shapefile is not None:
            issues.extend(_check_shapefile(f"where.{name}.shapefile", entry.shapefile))

    for plot_name, plot in cfg.plots.items():
        support = plot.support_source()
        drawn = plot.plot_sources() + ([support] if support else [])
        networks = [s for s in dict.fromkeys(drawn) if cfg.sources[s].form == "points"]
        for entry_name in plot.where or []:
            sites = cfg.where[entry_name].sites
            if sites is None:
                continue
            where = f"plots.{plot_name}.where.{entry_name}"
            known = {s: tables.get(s) for s in networks if tables.get(s) is not None}
            if isinstance(sites, dict):
                for source, stations in known.items():
                    missing = sorted(set(sites) - set(stations.columns))
                    if missing:
                        issues.append(
                            Issue(
                                "error",
                                where,
                                f"{missing} not a column of {source}'s table {stations.table} (has {stations.columns}).",
                            )
                        )
                continue
            if not known:
                continue
            for value in sites:
                counts = {s: len(st.match(value)) for s, st in known.items()}
                if not any(counts.values()):
                    hints = sorted(
                        {h for st in known.values() for h in st.suggest(value)}
                    )
                    hint = f" Close: {hints}." if hints else ""
                    issues.append(
                        Issue(
                            "error",
                            where,
                            f"no station {value!r} in {sorted(known)}.{hint}",
                        )
                    )
                for source, count in counts.items():
                    if count > 1:
                        issues.append(
                            Issue(
                                "error",
                                where,
                                f"{value!r} names {count} stations of {source}; use its key.",
                            )
                        )
    return issues


def _check_shapefile(where: str, shapefile) -> list[Issue]:
    try:
        frame = gpd.read_file(shapefile.path, rows=1)
    except Exception as err:
        return [Issue("error", where, f"cannot read {shapefile.path} ({err}).")]
    if shapefile.field not in frame.columns:
        return [
            Issue(
                "error",
                where,
                f"{shapefile.field!r} is not a column of {shapefile.path} (has {list(frame.columns)}).",
            )
        ]
    return []


def figure_count(cfg: ConfigFile, plot) -> int | None:
    """How many figures a plot writes; None when only its data can tell."""
    vars_n = (
        len(plot.vars)
        if isinstance(plot, CustomPlot) and plot.vars
        else len(cfg.plot_vars(plot)) or 1
    )
    when_n = len(plot.when) if isinstance(plot.when, list) else 1
    wheres = plot.where or [None]
    if "site" not in plot.per:
        return vars_n * when_n * len(wheres)
    total = 0
    for entry_name in wheres:
        count = _site_count(
            cfg, plot, cfg.where.get(entry_name) if entry_name else None
        )
        if count is None:
            return None
        total += count
    return vars_n * when_n * total


def _site_count(cfg: ConfigFile, plot, entry) -> int | None:
    """Stations a plot's support holds under one where entry."""
    networks = [s for s in plot.plot_sources() if cfg.sources[s].form == "points"]
    support = plot.support_source()
    if support is not None and cfg.sources[support].form == "points":
        networks = [support]
    if entry is not None and any(
        getattr(entry, k) is not None for k in ("polygon", "shapefile", "clip_to")
    ):
        return None
    sites = entry.sites if entry is not None else None
    total = 0
    for source in networks:
        try:
            stations = stations_of(cfg.sources[source])
        except (OSError, ValueError):
            return None
        if stations is None:
            if isinstance(sites, list):
                total += len(sites)
                continue
            return None
        rows = range(len(stations.keys))
        if isinstance(sites, list):
            rows = sorted({i for v in sites for i in stations.match(v)})
        elif isinstance(sites, dict):
            if set(sites) - set(stations.columns):
                return None
            rows = stations.filter(sites)
        if stations.available is not None:
            rows = [i for i in rows if stations.keys[i] in stations.available]
        total += len(rows)
    return total
