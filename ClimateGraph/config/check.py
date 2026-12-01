"""Checks that read the disk: files, station tables, and how many figures a run writes.

Kept apart from the schema, which reads nothing, so a control file can be
validated on a machine that does not have its data.
"""

import difflib
import glob
import re
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import pandas as pd

from ClimateGraph.reader import Reader
from ClimateGraph.utils.table_utils import (
    POINT_COLUMN_ALIASES,
    norm_key,
    read_table,
    resolve_column,
)

from .model import ConfigFile
from .plots import CustomPlot
from .sources import PATH_FIELDS, PointsTable, SourceConfig

_FIELD = re.compile(r"\{(" + "|".join(PATH_FIELDS) + r")\}")


@dataclass(frozen=True)
class Issue:
    """One problem found on disk."""

    level: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper()} {self.where}: {self.message}"


@dataclass
class Stations:
    """A source's stations as its table lists them, and the files that back them."""

    keys: list[str]
    ids: list[str]
    columns: list[str]
    table: Path | None
    frame: pd.DataFrame | None = None
    available: set[str] | None = None
    """Keys with data files, when the file names say so; None when unknown."""

    def match(self, value) -> list[int]:
        """Rows whose id or key is ``value``."""
        wanted = norm_key(value)
        return [
            i
            for i, (k, n) in enumerate(zip(self.keys, self.ids, strict=True))
            if wanted in (norm_key(k), norm_key(n))
        ]

    def filter(self, conditions: dict) -> list[int] | None:
        """Rows meeting every ``{column: value or [values]}``; None without a table."""
        if self.frame is None:
            return None
        keep = pd.Series(True, index=self.frame.index)
        for column, wanted in conditions.items():
            values = {
                norm_key(v) for v in (wanted if isinstance(wanted, list) else [wanted])
            }
            keep &= self.frame[column].map(norm_key).isin(values)
        return [i for i, k in enumerate(keep) if k]

    def suggest(self, value) -> list[str]:
        return difflib.get_close_matches(str(value), [*self.ids, *self.keys], n=3)


def glob_pattern(path: str) -> str:
    """A path with its placeholders widened to ``*``."""
    return _FIELD.sub("*", path)


def source_paths(source: SourceConfig) -> list[str]:
    if source.path is None:
        return []
    return [source.path] if isinstance(source.path, str) else list(source.path)


def stations_of(source: SourceConfig) -> Stations | None:
    """The stations a source's table lists; None when it has no table.

    Raises
    ------
    ValueError
        If the table cannot be read or lacks a declared column.
    """
    if source.points is not None:
        points = source.points
        if isinstance(points, list):
            names = [p.name for p in points]
            return Stations(
                keys=names, ids=names, columns=["name", "lat", "lon"], table=None
            )
        table = points if not isinstance(points, PointsTable) else points.table
        frame = read_table(Path(table))
        configured = points if isinstance(points, PointsTable) else None
        name = resolve_column(
            frame.columns,
            "name",
            configured.name if configured else None,
            POINT_COLUMN_ALIASES["name"],
        )
        for logical in ("lat", "lon"):
            resolve_column(
                frame.columns,
                logical,
                getattr(configured, logical, None),
                POINT_COLUMN_ALIASES[logical],
            )
        names = [str(v) for v in frame[name]]
        return Stations(
            keys=names,
            ids=names,
            columns=list(frame.columns),
            table=Path(table),
            frame=frame,
        )
    if source.sites is None:
        return None
    sites = source.sites
    frame = read_table(sites.table)
    key = sites.key or Reader.lookup(source.reader).default_station_key
    ident = sites.id or key
    for role, column in (("key", key), ("id", ident)):
        if column not in frame.columns:
            raise ValueError(
                f"sites.{role} {column!r} is not a column of {sites.table} (has {list(frame.columns)})."
            )
    stations = Stations(
        keys=[str(v) for v in frame[key]],
        ids=[str(v) for v in frame[ident]],
        columns=list(frame.columns),
        table=sites.table,
        frame=frame,
    )
    reader = Reader.lookup(source.reader)
    if reader.__name__ == "StationPerFileReader":
        stems = {
            norm_key(Path(f).stem)
            for p in source_paths(source)
            for f in glob.glob(glob_pattern(p))
        }
        stations.available = {k for k in stations.keys if norm_key(k) in stems}
    return stations


def check_files(cfg: ConfigFile) -> list[Issue]:
    """Everything that reading the disk can show is wrong, without reading data."""
    issues: list[Issue] = []
    tables: dict[str, Stations | None] = {}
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
