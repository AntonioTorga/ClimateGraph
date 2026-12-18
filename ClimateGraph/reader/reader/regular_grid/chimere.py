"""Reader for CHIMERE model output."""

import logging
import re
from pathlib import Path

import pandas as pd
import xarray as xr

from ..reader import ReadSpec
from .default import DefaultRegularGridReader

log = logging.getLogger(__name__)


class Chimere(DefaultRegularGridReader):
    rename = {
        "nav_lat": "latitude",
        "nav_lon": "longitude",
        "time_counter": "time",
        "bottom_top": "z",
    }

    # chim_..._2018010100_24_fdcyt.nc: starts 2018-01-01 00h and holds 24 hours.
    _NAMED_SPAN = re.compile(r"_(\d{10})_(\d+)_")

    @classmethod
    def file_time_spans(
        cls, paths: list[Path]
    ) -> list[tuple[pd.Timestamp, pd.Timestamp] | None]:
        """Spans from the file names; a name that does not parse falls back to its header."""
        spans = []
        for path in paths:
            match = cls._NAMED_SPAN.search(Path(path).name)
            if match is None:
                spans.append(cls._header_span(Path(path)))
                continue
            start = pd.to_datetime(match.group(1), format="%Y%m%d%H")
            hours = pd.Timedelta(hours=int(match.group(2)))
            spans.append((start, start + hours - pd.Timedelta(1, "ns")))
        return spans

    @classmethod
    def _postprocess(cls, ds: xr.Dataset, spec: ReadSpec) -> xr.Dataset:
        """Shape CHIMERE output into the common grid layout."""
        return ds
