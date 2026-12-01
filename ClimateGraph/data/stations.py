"""A source's station table: which stations exist, how they are keyed and named."""

from __future__ import annotations

import difflib
import glob
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from ClimateGraph.reader import Reader
from ClimateGraph.utils.table_utils import (
    POINT_COLUMN_ALIASES,
    norm_key,
    read_table,
    resolve_column,
)

if TYPE_CHECKING:
    from ClimateGraph.config.sources import SourceConfig

_SITE_FIELD = re.compile(r"\{(year|month|site)\}")


@dataclass
class StationTable:
    """Stations as a table lists them: their keys, their names and their attributes."""

    keys: list[str]
    """What the data files call each station."""
    ids: list[str]
    """What titles and filenames call each station."""
    frame: pd.DataFrame | None = None
    table: Path | None = None
    key_column: str | None = None
    id_column: str | None = None
    lats: list[float] = field(default_factory=list)
    lons: list[float] = field(default_factory=list)
    available: set[str] | None = None
    """Keys with data files, when the file names say so; None when unknown."""

    @property
    def columns(self) -> list[str]:
        return (
            list(self.frame.columns)
            if self.frame is not None
            else ["name", "lat", "lon"]
        )

    def match(self, value) -> list[int]:
        """Rows whose key or id is ``value``."""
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
        """Names and keys close to ``value``, for an error message."""
        return difflib.get_close_matches(str(value), [*self.ids, *self.keys], n=3)

    def keys_for(self, values: list) -> list[str]:
        """The keys of the stations ``values`` name, by key or id, in table order.

        Raises
        ------
        ValueError
            If a value names no station.
        """
        rows: set[int] = set()
        for value in values:
            found = self.match(value)
            if not found:
                raise ValueError(
                    f"no station {value!r} in {self.table or 'the points'}."
                )
            rows.update(found)
        return [self.keys[i] for i in sorted(rows)]

    @classmethod
    def of(cls, source: SourceConfig) -> StationTable | None:
        """The table a source declares; None when its stations come only from its data.

        Raises
        ------
        ValueError
            If the table lacks a declared column.
        OSError
            If the table cannot be read.
        """
        if source.points is not None:
            return cls._of_points(source.points)
        if source.sites is None:
            return None
        sites = source.sites
        frame = read_table(sites.table)
        reader = Reader.lookup(source.reader)
        key = sites.key or reader.default_station_key
        ident = sites.id or key
        for role, column in (("key", key), ("id", ident)):
            if column not in frame.columns:
                raise ValueError(
                    f"sites.{role} {column!r} is not a column of {sites.table} "
                    f"(has {list(frame.columns)})."
                )
        stations = cls(
            keys=[norm_key(v) for v in frame[key]],
            ids=[str(v) for v in frame[ident]],
            frame=frame,
            table=Path(sites.table),
            key_column=key,
            id_column=ident,
        )
        if reader.__name__ == "StationPerFileReader":
            paths = [source.path] if isinstance(source.path, str) else source.path
            stems = {
                norm_key(Path(f).stem)
                for p in paths
                for f in glob.glob(_SITE_FIELD.sub("*", p))
            }
            stations.available = {k for k in stations.keys if k in stems}
        return stations

    @classmethod
    def _of_points(cls, points) -> StationTable:
        if isinstance(points, list):
            return cls(
                keys=[p.name for p in points],
                ids=[p.name for p in points],
                lats=[p.lat for p in points],
                lons=[p.lon for p in points],
            )
        configured = points if not isinstance(points, (str, Path)) else None
        table = Path(configured.table) if configured else Path(points)
        frame = read_table(table)
        columns = {
            logical: resolve_column(
                frame.columns,
                logical,
                getattr(configured, logical, None),
                POINT_COLUMN_ALIASES[logical],
            )
            for logical in ("name", "lat", "lon")
        }
        names = [str(v) for v in frame[columns["name"]]]
        return cls(
            keys=names,
            ids=names,
            frame=frame,
            table=table,
            key_column=columns["name"],
            id_column=columns["name"],
            lats=[float(v) for v in frame[columns["lat"]]],
            lons=[float(v) for v in frame[columns["lon"]]],
        )
