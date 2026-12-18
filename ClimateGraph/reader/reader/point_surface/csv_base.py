"""Base reader for station data stored as tables.

Drives the per-file loop itself, since tabular inputs cannot go through
``open_mfdataset``, and attaches station coordinates from a metadata file.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import xarray as xr

from ClimateGraph.utils.table_utils import norm_key, read_table

from ..reader import ReadSpec
from .default import DefaultPointSurfaceReader

# The canonical coordinate a station's display name lands on, whatever the
# metadata column was called.
STATION_NAME_COORD = "station_name"


class CSVPointSurfaceReader(DefaultPointSurfaceReader):
    """Shared base for CSV/Excel point-surface readers.

    The layout-specific readers (station-per-file, single-file,
    variable-per-file) live in CSV/Excel rather than NetCDF and share three
    concerns this base centralises:

    1. **Per-file open is not NetCDF.** The default ``_open_many`` uses
       ``xr.open_mfdataset``; here it routes safe-mode through the exact same
       per-file loop the unsafe path runs, so the two modes are identical for
       CSV input (subclasses only implement ``_open_one`` / ``_to_xarray``).
    2. **A station-metadata join.** ``_postprocess`` attaches every column of a
       sidecar metadata table onto the ``site`` dimension as a coordinate,
       including the ``latitude``/``longitude`` that ``PointSurface._set_geom``
       requires.
    3. **The canonical-name rename** is reused from ``DefaultPointSurfaceReader``
       (variable-per-file layouts set ``restrict_rename_to_present``).

    Subclasses set ``default_station_key``, ``default_time_col`` and
    ``latlon_aliases`` and implement ``_open_one`` / ``_to_xarray`` / ``_join``.
    """

    # Pieces hold one (variable-per-file) or a disjoint set (station-per-file)
    # of vars; filter the rename map to what's actually present in each piece.
    restrict_rename_to_present = True

    sites_table = True

    class Options(DefaultPointSurfaceReader.Options):
        """Adds the data file's time column."""

        time_col: str | None = None

    # Subclass-supplied defaults; overridable per data block via ``spec.extras``.
    default_station_key: str = "station_id"
    default_time_col: str = "time"
    # Maps the metadata file's lat/lon column names onto the canonical
    # ``latitude``/``longitude`` the rest of the pipeline expects.
    latlon_aliases: dict[str, str] = {}

    # ----- safe == unsafe for CSV ----------------------------------------

    @classmethod
    def _open_many(cls, paths: list[Path], spec: ReadSpec) -> xr.Dataset:
        """Run the per-file hooks in a plain loop (mirrors the unsafe path).

        ``xr.open_mfdataset`` only understands NetCDF-like engines, so the
        default safe-mode implementation can't be used. Routing both modes
        through the same loop also makes ``safe`` and ``unsafe`` produce
        byte-identical datasets for CSV input.
        """
        pieces = [
            cls._preprocess(cls._to_xarray(cls._open_one(p, spec), spec), spec)
            for p in paths
        ]
        return cls._join(pieces, spec)

    # ----- metadata join --------------------------------------------------

    @classmethod
    def _postprocess(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Attach the station metadata once the values are assembled."""
        ds = cls._attach_metadata(ds, spec)
        return super()._postprocess(ds, spec)

    @classmethod
    def _attach_metadata(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Join a station-metadata table onto the ``site`` dimension.

        Every metadata column becomes a ``(site,)`` coordinate. Stations with
        no matching metadata row get NaN-filled coordinates rather than being
        dropped. The join keys are normalised on both sides via
        ``_norm_site_key`` so e.g. integer ids in the metadata match string
        filename-stem ids on the data, or accented station names match their
        ASCII-uppercased CSV column headers (see subclass overrides).
        """
        meta_path = spec.extras.get("metadata")
        if meta_path is None:
            raise ValueError(
                f"{cls.__name__} requires a 'metadata' path in the data block."
            )
        meta = cls._read_metadata(Path(meta_path))

        key = spec.extras.get("station_key", cls.default_station_key)
        if key not in meta.columns:
            raise ValueError(
                f"{cls.__name__}: station key {key!r} not in metadata columns "
                f"{list(meta.columns)}."
            )
        meta = meta.set_index(key).rename(columns=cls.latlon_aliases)
        meta = cls._canonical_station_name(meta, spec)

        # Normalise the metadata index to the canonical join key and drop any
        # duplicate stations (keep first) so reindex can align unambiguously.
        meta.index = [cls._norm_site_key(v) for v in meta.index]
        meta = meta[~meta.index.duplicated(keep="first")]

        site_keys = [cls._norm_site_key(v) for v in ds["site"].values]
        meta = meta.reindex(site_keys)

        for col in meta.columns:
            ds = ds.assign_coords({col: ("site", meta[col].to_numpy())})
        return ds

    @classmethod
    def _canonical_station_name(cls, meta: pd.DataFrame, spec: ReadSpec):
        """Rename the declared display-name column to ``station_name``.

        A dataset that declares ``station_name: nombre`` gets that column
        under one fixed coordinate name, so everything downstream can look for
        ``station_name`` without knowing what the sidecar called it. Datasets
        that declare nothing are untouched.

        Parameters
        ----------
        meta : pd.DataFrame
            The metadata table, already indexed by the station key.
        spec : ReadSpec
            Carries ``station_name`` in ``extras`` when the data block set it.

        Returns
        -------
        pd.DataFrame
            The table, with the display-name column canonically named.

        Raises
        ------
        ValueError
            If the declared column is not in the table.
        """
        column = spec.extras.get("station_name")
        if column is None:
            return meta
        if column == STATION_NAME_COORD:
            return meta
        if column not in meta.columns:
            raise ValueError(
                f"{cls.__name__}: station_name {column!r} not in metadata "
                f"columns {list(meta.columns)}."
            )
        return meta.rename(columns={column: STATION_NAME_COORD})

    @staticmethod
    def _read_metadata(path: Path) -> pd.DataFrame:
        """Read the metadata sidecar — Excel by suffix, else CSV."""
        return read_table(path)

    @staticmethod
    def _norm_site_key(value) -> str:
        """Canonicalise a station id for the metadata join.

        Subclasses with text station names (e.g. variable-per-file with
        accented headers) override this.
        """
        return norm_key(value)
