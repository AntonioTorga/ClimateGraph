"""CSV layout: one row per measurement, each with its own time and place."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import xarray as xr

from ClimateGraph.utils.table_utils import POINT_COLUMN_ALIASES, resolve_column

from ..reader import Reader, ReadSpec


class MobileCSVReader(Reader):
    """A mobile station, a transect or any measurement that moves.

    Each row holds a time, a latitude, a longitude and the measured values.
    The result has one dimension, ``obs``, with ``time``, ``latitude`` and
    ``longitude`` as coordinates of every row. Files are concatenated row-wise.
    """

    type_aliases = ["mobile-csv"]
    topology = "Obs"

    class Options(Reader.Options):
        """Which columns hold the time and the place."""

        time_col: str = "time"
        lat_col: str | None = None
        lon_col: str | None = None

    @classmethod
    def _open_many(cls, paths: list[Path], spec: ReadSpec) -> xr.Dataset:
        """Run the per-file hooks in a plain loop; CSV is not for ``open_mfdataset``."""
        pieces = [
            cls._preprocess(cls._to_xarray(cls._open_one(p, spec), spec), spec)
            for p in paths
        ]
        return cls._join(pieces, spec)

    @classmethod
    def _open_one(cls, path: Path, spec: ReadSpec) -> pd.DataFrame:
        """Read one file's rows."""
        return pd.read_csv(path)

    @classmethod
    def _to_xarray(cls, raw: pd.DataFrame, spec: ReadSpec) -> xr.Dataset:
        """Rows to a dataset on ``obs``, the place and time as row coordinates."""
        time_col = spec.extras.get("time_col") or "time"
        lat = resolve_column(
            raw.columns, "lat", spec.extras.get("lat_col"), POINT_COLUMN_ALIASES["lat"]
        )
        lon = resolve_column(
            raw.columns, "lon", spec.extras.get("lon_col"), POINT_COLUMN_ALIASES["lon"]
        )
        if time_col not in raw.columns:
            raise ValueError(
                f"{cls.__name__}: no time column {time_col!r} (has {list(raw.columns)})."
            )
        frame = raw.rename(
            columns={time_col: "time", lat: "latitude", lon: "longitude"}
        )
        frame["time"] = pd.to_datetime(frame["time"]).astype("datetime64[ns]")
        values = frame.drop(columns=["time", "latitude", "longitude"])
        ds = xr.Dataset(
            {name: ("obs", values[name].to_numpy()) for name in values.columns},
            coords={
                c: ("obs", frame[c].to_numpy())
                for c in ("time", "latitude", "longitude")
            },
        )
        return ds

    @classmethod
    def _preprocess(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Rename file columns to canonical names and keep the declared variables."""
        rename = dict(spec.extras.get("rename", {}))
        if spec.vars is not None:
            rename.update(
                {d["name"]: name for name, d in spec.vars.items() if d.get("name")}
            )
        ds = ds.rename({k: v for k, v in rename.items() if k in ds.variables})
        if spec.vars is not None:
            ds = ds.drop_vars([v for v in ds.data_vars if v not in spec.vars])
        return ds

    @classmethod
    def _join(cls, pieces: list[xr.Dataset], spec: ReadSpec) -> xr.Dataset:
        """Stack the files' rows, in time order."""
        ds = pieces[0] if len(pieces) == 1 else xr.concat(pieces, dim="obs")
        order = ds["time"].argsort().values
        return ds.isel(obs=order)
