"""A source: the description of a dataset, and reading it into a form.

``Source.ingest`` is the only way data gets read: explicitly, for the
variables, period and stations asked for. Nothing is read when a ``Source`` is
built.
"""

from __future__ import annotations

import glob
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.config.sources import SourceConfig, parse_var, path_fields
from ClimateGraph.reader import Reader
from ClimateGraph.reader.reader.reader import ReadSpec
from ClimateGraph.utils.dataset_utils import operation_names
from ClimateGraph.utils.general_utils import manage_time_interval
from ClimateGraph.utils.table_utils import norm_key

from .forms import FORMS, UNITS, Form, form_kind
from .stations import StationTable

log = logging.getLogger(__name__)

Window = tuple[pd.Timestamp, pd.Timestamp]


def windows_of(when: str | list[str] | None) -> list[Window]:
    """The periods a ``when`` names, as (start, end) pairs."""
    if when is None:
        return []
    return [
        manage_time_interval(w) for w in ([when] if isinstance(when, str) else when)
    ]


class Source:
    """One entry of ``sources:``."""

    def __init__(self, name: str, config: SourceConfig):
        self.name = name
        self.config = config
        self.reader: type[Reader] | None = (
            Reader.lookup(config.reader) if config.reader else None
        )
        self._stations: StationTable | None | bool = False

    def __repr__(self) -> str:
        return f"Source({self.name!r}, {self.kind})"

    @property
    def kind(self) -> str:
        """``grid``, ``points`` or ``obs``: the form this source reads into."""
        if self.reader is None:
            return "points"
        return form_kind(self.reader.topology)

    @property
    def stations(self) -> StationTable | None:
        """The station table, read once; None when the source has none."""
        if self._stations is False:
            self._stations = StationTable.of(self.config)
        return self._stations

    @property
    def time_offset(self) -> pd.Timedelta:
        hours = (self.config.read or {}).get("time_offset") or 0
        return pd.Timedelta(hours=float(hours))

    def site_keys(self, values: list | dict) -> list[str] | None:
        """The keys of the stations a ``where.sites`` names; None when only the data can tell."""
        stations = self.stations
        if isinstance(values, dict):
            if stations is None or set(values) - set(stations.columns):
                return None
            return [stations.keys[i] for i in stations.filter(values)]
        if stations is None:
            return [norm_key(v) for v in values]
        return stations.keys_for(values)

    # ---- which files --------------------------------------------------------

    def files(
        self, when: str | list[str] | None = None, sites: list[str] | None = None
    ) -> list[Path]:
        """The files to open for a period and a set of stations.

        ``{year}``/``{month}`` take the years (months) of ``when``, and
        ``{site}`` the stations; without them they match anything. Files whose
        time span the reader can tell and that miss every period are left out.
        A requested year with no file is warned about, not an error.

        Raises
        ------
        ValueError
            If no file is left to open.
        """
        windows = [
            (a - self.time_offset, b - self.time_offset) for a, b in windows_of(when)
        ]
        files, missing, templated = self._globbed(windows, sites)

        if windows and files and self.reader is not None:
            spans = self.reader.file_time_spans([Path(f) for f in files])
            files = [
                f
                for f, span in zip(files, spans, strict=True)
                if span is None or _overlaps(span, windows)
            ]
            if not templated:
                missing |= (
                    _uncovered_years(windows, [s for s in spans if s is not None])
                    if all(spans)
                    else set()
                )

        if missing:
            log.warning(
                "source %s: no files for %s, which the plots ask for; going on without them.",
                self.name,
                ", ".join(sorted(missing)),
            )
        if not files:
            raise ValueError(
                f"source {self.name}: no file to read for {when or 'any period'}."
            )
        return [Path(f) for f in files]

    def candidates(
        self, when: str | list[str] | None = None, sites: list[str] | None = None
    ) -> list[Path]:
        """Every file a read of this period and these stations could open, and the station tables.

        The path patterns only: unlike ``files``, no file is opened to tell its
        time span.
        """
        tables = [
            Path(t)
            for t in (
                self.config.sites.table if self.config.sites else None,
                getattr(self.config.points, "table", self.config.points),
            )
            if isinstance(t, (str, Path))
        ]
        if self.config.points is not None:
            return tables
        windows = [
            (a - self.time_offset, b - self.time_offset) for a, b in windows_of(when)
        ]
        found, _, _ = self._globbed(windows, sites if self._sites_in_path() else None)
        return [Path(f) for f in found] + tables

    def _globbed(
        self, windows: list[Window], sites: list[str] | None
    ) -> tuple[list[str], set[str], bool]:
        """The files the path patterns match; the periods or stations with none; whether a pattern is templated."""
        paths = (
            [self.config.path]
            if isinstance(self.config.path, str)
            else list(self.config.path)
        )
        # Without stations asked for, {site} means every station of the table,
        # not `*`, which would also match the table when it sits beside the data.
        asked = sites is not None
        if sites is None and self.stations is not None:
            sites = list(self.stations.keys)
        missing: set[str] = set()
        found: list[str] = []
        templated = False
        for path in paths:
            fields = path_fields(path)
            if not fields:
                found.extend(sorted(glob.glob(path)))
                continue
            templated = True
            for pattern, label in self._expand(path, fields, windows, sites, asked):
                matched = sorted(glob.glob(pattern))
                if not matched and label:
                    missing.add(label)
                found.extend(matched)
        return list(dict.fromkeys(found)), missing, templated

    def _expand(self, path, fields, windows, sites, asked: bool = True):
        """Concrete glob patterns for a templated path, each with what it stands for."""
        if "month" in fields and windows:
            pairs = sorted(
                {
                    (p.year, p.month)
                    for a, b in windows
                    for p in pd.period_range(a, b, freq="M")
                }
            )
            if "year" not in fields:
                pairs = sorted({(None, m) for _, m in pairs})
        elif "year" in fields and windows:
            pairs = [
                (y, None)
                for y in sorted(
                    {y for a, b in windows for y in range(a.year, b.year + 1)}
                )
            ]
        else:
            pairs = [
                ("*" if "year" in fields else None, "*" if "month" in fields else None)
            ]
        stations = [norm_key(s) for s in sites] if sites and "site" in fields else ["*"]
        for year, month in pairs:
            for site in stations:
                values = {"year": year, "month": _two(month), "site": site}
                pattern = path.format(**{k: values[k] for k in fields})
                parts = []
                if year not in ("*", None):
                    parts.append(
                        f"{year}"
                        + (f"-{_two(month)}" if month not in ("*", None) else "")
                    )
                elif month not in ("*", None):
                    parts.append(f"month {_two(month)}")
                if site != "*" and asked:
                    parts.append(f"station {site}")
                # A station of the table with no file is not news unless asked for.
                yield pattern, " ".join(parts) or None

    # ---- reading ------------------------------------------------------------

    def ingest(
        self,
        vars: list[str] | None = None,
        when: str | list[str] | None = None,
        sites: list[str] | None = None,
    ) -> Form:
        """Read the source into its form.

        Parameters
        ----------
        vars : list[str] | None
            Canonical variables to keep; None keeps every declared one. The
            variables an operation needs are read and then dropped.
        when : str | list[str] | None
            Periods to read; the result spans from the first start to the last end.
        sites : list[str] | None
            Station keys to keep; None keeps every station.

        Returns
        -------
        Form
            ``Grid``, ``Points`` or ``Obs``, each variable's unit in its
            ``units`` attribute.
        """
        if self.config.points is not None:
            return self._points()

        specs = self._var_specs(vars)
        files = self.files(when, sites if self._sites_in_path() else None)
        options = self.reader.Options.model_validate(self.config.read or {})
        extras = {
            k: v
            for k, v in options.model_dump(exclude={"load_mode", "open_engine"}).items()
            if v not in (None, {}, [])
        }
        if self.config.reduce:
            extras["dim_reduce"] = self.config.reduce
        if self.config.sites is not None:
            extras["metadata"] = str(self.config.sites.table)
            if self.config.sites.key:
                extras["station_key"] = self.config.sites.key
        spec = ReadSpec(
            paths=files,
            vars=specs,
            load_mode=options.load_mode,
            engine=options.open_engine,
            extras=extras,
        )
        ds = self.reader.read(spec)
        if self.kind == "points":
            # A variable on stations alone (region, zone) describes them, not the weather.
            attributes = [v for v in ds.data_vars if ds[v].dims == ("site",)]
            ds = ds.set_coords(attributes)

        if specs is not None:
            wanted = list(vars) if vars is not None else list(specs)
            ds = ds.drop_vars([v for v in ds.data_vars if v not in wanted])
            for var in ds.data_vars:
                unit = specs.get(var, {}).get("unit")
                if unit:
                    ds[var].attrs[UNITS] = unit
        ds = self._trim(ds, windows_of(when))
        if self.kind == "points":
            ds = self._name_sites(ds, sites)
        return FORMS[self.kind](ds, self.name)

    def _var_specs(self, vars: list[str] | None) -> dict | None:
        """Reader specs for the variables asked for and those their operations use."""
        declared = self.config.vars
        if declared is None:
            if vars is not None:
                return {v: {"name": v, "unit": None, "operation": None} for v in vars}
            return None
        if isinstance(declared, list):
            specs = {n: {"name": n, "unit": None, "operation": None} for n in declared}
        else:
            specs = {n: parse_var(e).model_dump() for n, e in declared.items()}
        if vars is None:
            return specs
        unknown = [v for v in vars if v not in specs]
        if unknown:
            raise ValueError(
                f"source {self.name} does not declare {unknown} (declares {list(specs)})."
            )
        needed = set(vars)
        for var in vars:
            operation = specs[var].get("operation")
            if operation:
                needed |= operation_names(operation) - {"x", var}
        return {n: s for n, s in specs.items() if n in needed}

    def _sites_in_path(self) -> bool:
        paths = (
            [self.config.path]
            if isinstance(self.config.path, str)
            else self.config.path
        )
        return any("site" in path_fields(p) for p in paths)

    def _trim(self, ds: xr.Dataset, windows: list[Window]) -> xr.Dataset:
        """Keep the span from the first period's start to the last one's end."""
        if not windows or "time" not in ds.coords:
            return ds
        start, end = min(a for a, _ in windows), max(b for _, b in windows)
        if "time" in ds.indexes:
            return ds.sel(time=slice(start, end))
        times = ds["time"].values
        return ds.isel(
            {
                ds["time"].dims[0]: (times >= np.datetime64(start))
                & (times <= np.datetime64(end))
            }
        )

    def _name_sites(self, ds: xr.Dataset, sites: list[str] | None) -> xr.Dataset:
        """Name each station by its ``id``, keep its key, mark its network, keep the asked ones."""
        raw = [str(s) for s in ds["site"].values]
        normalise = getattr(self.reader, "_norm_site_key", norm_key)
        if sites is not None:
            wanted = {normalise(s) for s in sites}
            keep = [normalise(r) in wanted for r in raw]
            ds = ds.isel(site=np.flatnonzero(keep))
            raw = [r for r, k in zip(raw, keep, strict=True) if k]
        stations = self.stations
        if stations is not None and stations.id_column != stations.key_column:
            by_key = {
                normalise(k): i
                for k, i in zip(stations.keys, stations.ids, strict=True)
            }
            ids = [by_key.get(normalise(r), r) for r in raw]
            repeated = sorted({i for i in ids if ids.count(i) > 1})
            if repeated:
                raise ValueError(
                    f"source {self.name}: sites.id names more than one station: {repeated}."
                )
            ds = ds.assign_coords({stations.key_column: ("site", raw)}).assign_coords(
                site=ids
            )
        return ds.assign_coords(network=("site", [self.name] * ds.sizes["site"]))

    def _points(self) -> Form:
        """A points source: the places, no values."""
        stations = self.stations
        ds = xr.Dataset(
            coords={
                "site": stations.ids,
                "latitude": ("site", stations.lats),
                "longitude": ("site", stations.lons),
                "network": ("site", [self.name] * len(stations.ids)),
            }
        )
        return FORMS["points"](ds, self.name)


def _two(month) -> str | None:
    return f"{month:02d}" if isinstance(month, int) else month


def _overlaps(span: Window, windows: list[Window]) -> bool:
    start, end = span
    return any(start <= b and end >= a for a, b in windows)


def _uncovered_years(windows: list[Window], spans: list[Window]) -> set[str]:
    """Years a period asks for that no file's span reaches."""
    asked = {y for a, b in windows for y in range(a.year, b.year + 1)}
    covered = {y for a, b in spans for y in range(a.year, b.year + 1)}
    return {str(y) for y in sorted(asked - covered)}
