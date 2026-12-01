"""Each file's time span, told without reading its data."""

from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.reader import Reader
from ClimateGraph.reader.reader.reader import Reader as BaseReader


def grid_file(path, start, periods):
    """An hourly defaultgrid NetCDF with a CF time coordinate."""
    time = pd.date_range(start, periods=periods, freq="h")
    xr.Dataset(
        {"pm25": (("time", "y", "x"), np.zeros((periods, 2, 2)))}, coords={"time": time}
    ).to_netcdf(path)
    return path


def test_wrf_reads_the_names():
    names = [f"/w/wrfout_d02_2016-01-0{d}_00:00:00" for d in (1, 2, 3)]
    spans = Reader.lookup("wrf").file_time_spans([Path(n) for n in names])
    assert spans[0] == (
        pd.Timestamp("2016-01-01"),
        pd.Timestamp("2016-01-02") - pd.Timedelta(1, "ns"),
    )
    # The last file gets the typical gap.
    assert spans[2][1] == pd.Timestamp("2016-01-04") - pd.Timedelta(1, "ns")


def test_chimere_reads_start_and_length():
    (span,) = Reader.lookup("chimere").file_time_spans(
        [Path("/c/chim_FDCYT9_X_2018010100_24_fdcyt.nc")]
    )
    assert span == (
        pd.Timestamp("2018-01-01"),
        pd.Timestamp("2018-01-02") - pd.Timedelta(1, "ns"),
    )


def test_a_grid_reads_its_time_variable(tmp_path):
    path = grid_file(tmp_path / "model.nc", "2019-03-01", 48)
    (span,) = Reader.lookup("defaultgrid").file_time_spans([path])
    assert span == (pd.Timestamp("2019-03-01"), pd.Timestamp("2019-03-02 23:00"))


def test_wrf_falls_back_to_the_header(tmp_path):
    path = grid_file(tmp_path / "cleaned.nc", "2019-03-01", 24)
    (span,) = Reader.lookup("wrf").file_time_spans([path])
    assert span[0] == pd.Timestamp("2019-03-01")


def test_readers_that_cannot_tell():
    assert BaseReader.file_time_spans.__func__(
        Reader.lookup("station-per-file"), [Path("a.csv")]
    ) == [None]
    assert Reader.lookup("defaultgrid").file_time_spans(
        [Path("/does/not/exist.nc")]
    ) == [None]
