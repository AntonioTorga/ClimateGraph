"""CSV layout: one file per variable."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import xarray as xr

from ClimateGraph.utils.table_utils import strip_accents

from ..reader import ReadSpec
from .csv_base import CSVPointSurfaceReader


class VariablePerFileReader(CSVPointSurfaceReader):
    """Reader for the variable-per-file CSV layout (one variable per file).

    Layout: one CSV per variable, each with a time column and one column per
    station (station names as headers), plus a metadata sheet (CSV/Excel). The
    variable a file carries is NOT inferred from its name — the data block
    supplies an explicit ``var_files`` mapping ``{canonical_var: filename}``.
    Originally written for Quito (REMMAQ), whose defaults this keeps.

    Station names in the CSV headers (e.g. ``ELCAMAL``, ``GUAMANI``) may be the
    ASCII-uppercased, space-stripped forms of accented names in the metadata
    (``El Camal``, ``Guamaní``); ``_norm_site_key`` reconciles them.
    """

    type_aliases = ["variable-per-file"]

    class Options(CSVPointSurfaceReader.Options):
        """Adds the file each variable is read from."""

        var_files: dict[str, str]

    default_station_key = "Estación"
    default_time_col = "Fecha"
    time_format = "%d-%b-%Y %H:%M:%S"
    latlon_aliases = {"Latitud": "latitude", "Longitud": "longitude"}

    @classmethod
    def _open_one(cls, path: Path, spec: ReadSpec) -> pd.DataFrame:
        """Read one variable's CSV into a frame."""
        time_col = spec.extras.get("time_col", cls.default_time_col)
        df = pd.read_csv(path)
        df[time_col] = pd.to_datetime(df[time_col], format=cls.time_format)
        # Resolve which canonical variable this file holds from var_files.
        df.attrs["var"] = cls._var_for(path, spec)
        return df

    @classmethod
    def _to_xarray(cls, raw: pd.DataFrame, spec: ReadSpec) -> xr.Dataset:
        """Convert one variable's frame into a dataset holding that variable."""
        time_col = spec.extras.get("time_col", cls.default_time_col)
        canonical = raw.attrs["var"]
        # Name the single data var as the file-native name so the inherited
        # rename maps it to the canonical name (no-op when they match).
        var_name = canonical
        if spec.vars is not None and canonical in spec.vars:
            var_name = spec.vars[canonical].get("name") or canonical

        df = raw.set_index(time_col)
        df.index.name = "time"
        df.columns.name = "site"
        da = xr.DataArray(df, name=var_name)
        return da.to_dataset()

    @classmethod
    def _join(cls, pieces: list[xr.Dataset], spec: ReadSpec) -> xr.Dataset:
        # Variable-per-file: combine the differing vars on shared time/site.
        """Merge the per-variable datasets into one."""
        return xr.merge(pieces)

    @classmethod
    def _var_for(cls, path: Path, spec: ReadSpec) -> str:
        """Work out which variable a file holds, from its name or the spec."""
        var_files = spec.extras.get("var_files")
        if not var_files:
            raise ValueError(
                f"{cls.__name__} requires a 'var_files' mapping "
                "{canonical_var: filename} in the data block."
            )
        for canonical, filename in var_files.items():
            if Path(filename).name == path.name:
                return canonical
        raise ValueError(
            f"{cls.__name__}: file {path.name!r} not found in var_files {var_files}."
        )

    @staticmethod
    def _norm_site_key(value) -> str:
        """Normalize a site identifier so metadata and data join reliably.

        Strips accents, drops spaces and uppercases, which turns the Excel
        ``"Guamaní"`` / ``"El Camal"`` into the CSV headers ``"GUAMANI"`` /
        ``"ELCAMAL"``.
        """
        return strip_accents(value).upper().replace(" ", "")
