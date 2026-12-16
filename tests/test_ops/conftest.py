"""Forms built in memory, all measuring one analytic field so values can be checked."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from ClimateGraph.data.forms import Grid, Obs, Points
from ClimateGraph.utils.resample_engine import get_engine

TIME = pd.date_range("2021-06-01", periods=48, freq="h")


def field(times, lat, lon):
    """PM2.5: grows north, east and through the day, continuously."""
    t = pd.DatetimeIndex(np.atleast_1d(times))
    hours = (t.hour + t.minute / 60).to_numpy()
    return (
        20 + 10 * (np.asarray(lat) + 33.5) + 5 * (np.asarray(lon) + 70.5) + 0.5 * hours
    )


def make_grid(n=21, name="MODEL", unit="ug/m**3", rotate=0.0, times=TIME):
    """A grid of n x n cells over (-34..-33, -71..-70), optionally rotated about its centre."""
    lat, lon = np.meshgrid(
        np.linspace(-34, -33, n), np.linspace(-71, -70, n), indexing="ij"
    )
    if rotate:
        angle = np.radians(rotate)
        dlat, dlon = lat + 33.5, lon + 70.5
        lat = -33.5 + dlat * np.cos(angle) - dlon * np.sin(angle)
        lon = -70.5 + dlat * np.sin(angle) + dlon * np.cos(angle)
    values = np.stack(
        [
            field([t] * lat.size, lat.ravel(), lon.ravel()).reshape(lat.shape)
            for t in times
        ]
    )
    ds = xr.Dataset(
        {"PM25": (("time", "y", "x"), values, {"units": unit})},
        coords={
            "time": times,
            "latitude": (("y", "x"), lat),
            "longitude": (("y", "x"), lon),
        },
    )
    return Grid(ds, name)


def make_points(sites, name="DMC", times=TIME, noise=0.0, unit="ug/m**3", extra=None):
    """Stations at {name: (lat, lon)} reading the field."""
    names = list(sites)
    lats = np.array([sites[s][0] for s in names])
    lons = np.array([sites[s][1] for s in names])
    values = np.stack(
        [
            field(times, np.full(len(times), la), np.full(len(times), lo))
            for la, lo in zip(lats, lons, strict=True)
        ],
        axis=1,
    )
    values = values + noise
    coords = {
        "time": times,
        "site": names,
        "latitude": ("site", lats),
        "longitude": ("site", lons),
        "network": ("site", [name] * len(names)),
    }
    coords.update({k: ("site", v) for k, v in (extra or {}).items()})
    return Points(
        xr.Dataset(
            {"PM25": (("time", "site"), values, {"units": unit})}, coords=coords
        ),
        name,
    )


def make_rows(n=40, name="MOVIL", periods=None):
    """A transect: n rows every 3 minutes from 08:00, diagonally across the grid."""
    times = pd.date_range("2021-06-01 08:00", periods=n, freq="3min")
    lats, lons = np.linspace(-33.9, -33.1, n), np.linspace(-70.9, -70.1, n)
    coords = {
        "time": ("obs", times.values),
        "latitude": ("obs", lats),
        "longitude": ("obs", lons),
    }
    if periods is not None:
        coords["time_bnds"] = (("obs", "bnds"), periods)
    ds = xr.Dataset(
        {"PM25": ("obs", field(times, lats, lons), {"units": "ug/m**3"})}, coords=coords
    )
    return Obs(ds, name)


STATIONS = {"Norte": (-33.2, -70.3), "Centro": (-33.5, -70.5), "Sur": (-33.8, -70.7)}


@pytest.fixture(autouse=True)
def fresh_neighbours():
    get_engine().clear()
    yield
    get_engine().clear()
