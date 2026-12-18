"""Small files on disk for reading v2 sources: grids by year, station CSVs, mobile rows."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from ClimateGraph.config.sources import SourceConfig


def grid_file(path, start: str, periods: int, z: int = 0):
    """A defaultgrid NetCDF: hourly, 3x4 cells, PM25, U and V, and O3/NO2 on z levels when asked."""
    time = pd.date_range(start, periods=periods, freq="h")
    lat, lon = np.meshgrid(
        np.linspace(-34, -33, 3), np.linspace(-71, -70, 4), indexing="ij"
    )
    data = {
        "pm25": (("time", "y", "x"), np.full((periods, 3, 4), 10.0)),
        "u10": (("time", "y", "x"), np.full((periods, 3, 4), 3.0)),
        "v10": (("time", "y", "x"), np.full((periods, 3, 4), 4.0)),
    }
    if z:
        levels = np.arange(1.0, z + 1)[None, :, None, None] * np.ones(
            (periods, z, 3, 4)
        )
        data["o3"] = (("time", "z", "y", "x"), levels)
        data["no2"] = (("time", "z", "y", "x"), levels)
    xr.Dataset(
        data,
        coords={
            "time": time,
            "latitude": (("y", "x"), lat),
            "longitude": (("y", "x"), lon),
        },
    ).to_netcdf(path)
    return path


@pytest.fixture
def grids(tmp_path):
    """One grid file per year, 2018 to 2020, each holding its first two days."""
    folder = tmp_path / "grid"
    folder.mkdir()
    for year in (2018, 2019, 2020):
        grid_file(folder / f"model_{year}.nc", f"{year}-01-01", 48, z=3)
    return folder


@pytest.fixture
def stations(tmp_path):
    """A station table and per-station CSVs for three of its four stations."""
    folder = tmp_path / "dmc"
    folder.mkdir()
    pd.DataFrame(
        {
            "station": [330020, 330030, 330019, 999999],
            "nombre": ["Quinta Normal", "Pudahuel", "Cerrillos", "Sin datos"],
            "latitud": [-33.44, -33.39, -33.49, -30.0],
            "longitud": [-70.68, -70.79, -70.71, -70.0],
        }
    ).to_csv(folder / "stations.csv", index=False)
    time = pd.date_range("2018-01-01", periods=48, freq="h")
    for i, code in enumerate((330020, 330030, 330019)):
        pd.DataFrame({"timestamp": time, "temperatura": np.arange(48.0) + i}).to_csv(
            folder / f"{code}.csv", index=False
        )
    return folder


def source(**fields) -> SourceConfig:
    return SourceConfig(**fields)
