"""Reader for WRF model output."""

import re
from itertools import pairwise
from pathlib import Path

import pandas as pd
import xarray as xr

from ..reader import ReadSpec
from .default import DefaultRegularGridReader


class Wrf(DefaultRegularGridReader):
    # `Time` and `XTIME` are alternatives, never both: cleaned NetCDF carries an
    # indexed `Time` coordinate, while raw wrfout leaves `Time` a bare dimension
    # and puts the valid times in `XTIME`. restrict_rename_to_present keeps
    # whichever the file actually has.
    rename = {
        "Time": "time",
        "XTIME": "time",
        "south_north": "y",
        "west_east": "x",
        "bottom_top": "z",
        "XLONG": "longitude",
        "XLAT": "latitude",
    }
    restrict_rename_to_present = True
    # Raw wrfout has no time index until `_postprocess` builds one, so the lazy
    # combine orders files by path instead of by coordinate.
    combine_kwargs = {"combine": "nested", "concat_dim": "time"}

    # wrfout_d02_2016-01-01_00:00:00 starts at the time it is named for.
    _NAMED_START = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{2})[:_](\d{2})[:_](\d{2})")

    @classmethod
    def file_time_spans(
        cls, paths: list[Path]
    ) -> list[tuple[pd.Timestamp, pd.Timestamp] | None]:
        """Spans from the file names, each ending where the next file starts.

        Reading 1825 headers over the network takes minutes; the names are
        instant. The last file of a run gets the typical gap. A name that does
        not parse falls back to its header.
        """
        starts = {}
        for path in paths:
            match = cls._NAMED_START.search(Path(path).name)
            if match:
                day, hh, mm, ss = match.groups()
                starts[path] = pd.Timestamp(f"{day} {hh}:{mm}:{ss}")
        ordered = sorted(starts, key=starts.get)
        gaps = [starts[b] - starts[a] for a, b in pairwise(ordered)]
        typical = pd.Series(gaps).median() if gaps else None
        spans = {}
        for i, path in enumerate(ordered):
            if i + 1 < len(ordered):
                end = starts[ordered[i + 1]]
            elif typical is not None:
                end = starts[path] + typical
            else:
                spans[path] = cls._header_span(Path(path))
                continue
            spans[path] = (starts[path], end - pd.Timedelta(1, "ns"))
        return [spans[p] if p in spans else cls._header_span(Path(p)) for p in paths]

    @classmethod
    def _preprocess(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Rename/drop, plus the lat/lon shape raw wrfout differs in.

        WRF writes ``XLAT``/``XLONG`` once per output time even though the grid
        is static, leaving them 3-D — which breaks the ``SwathDefinition`` that
        ``RegularGrid._set_geom`` builds for resampling.

        A no-op on input that already has 2-D lat/lon. Reads no values, so the
        lazy path does not touch all 1825 files while opening them.
        """
        ds = super()._preprocess(ds, spec)

        for coord in ("latitude", "longitude"):
            if coord in ds.coords and "time" in ds[coord].dims:
                ds = ds.assign_coords({coord: ds[coord].isel(time=0, drop=True)})

        return ds

    @classmethod
    def _postprocess(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Promote ``time`` to an index, once, after the files are combined.

        Renaming ``XTIME`` does not carry an index across, and ``reset_coords()``
        in the parent demotes a non-index ``time`` to a data variable. A no-op
        for ``_open_many``, which gets its index from the gathered timestamps;
        it serves the lazy and unsafe paths, which concat in path order.
        """
        ds = super()._postprocess(ds, spec)

        if "time" in ds.variables and "time" not in ds.indexes:
            ds = ds.set_index(time="time")

        return ds
