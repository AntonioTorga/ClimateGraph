"""A small v2 project on disk: three stations, a model on three levels, one file per year."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import xarray as xr
import yaml

from ClimateGraph.config import load_config

STATIONS = {
    330020: ("Quinta Normal", -33.44, -70.68),
    330030: ("Pudahuel", -33.39, -70.79),
    330019: ("Cerrillos", -33.49, -70.71),
}


def field(times, lat, lon):
    """Temperature in degC: grows north, east and through the day."""
    t = pd.DatetimeIndex(np.atleast_1d(times))
    return (
        10
        + 10 * (np.asarray(lat) + 33.5)
        + 5 * (np.asarray(lon) + 70.5)
        + 0.5 * (t.hour + t.minute / 60).to_numpy()
    )


@pytest.fixture
def project(tmp_path):
    """Write the data and return a function that writes and loads a v2 config over it."""
    (tmp_path / "dmc").mkdir()
    (tmp_path / "model").mkdir()
    pd.DataFrame(
        {
            "station": list(STATIONS),
            "nombre": [v[0] for v in STATIONS.values()],
            "latitud": [v[1] for v in STATIONS.values()],
            "longitud": [v[2] for v in STATIONS.values()],
            "region": [13, 13, 5],
        }
    ).to_csv(tmp_path / "dmc" / "stations.csv", index=False)
    # Only the periods the tests ask for: January to March 2018, and June 2019.
    periods = {
        2018: ("2018-01-01", "2018-03-31 23:00"),
        2019: ("2019-06-01", "2019-06-30 23:00"),
    }
    time = pd.DatetimeIndex(
        np.concatenate([pd.date_range(a, b, freq="h") for a, b in periods.values()])
    )
    for code, (_, lat, lon) in STATIONS.items():
        values = field(time, np.full(len(time), lat), np.full(len(time), lon))
        pd.DataFrame({"timestamp": time, "temperatura": values}).to_csv(
            tmp_path / "dmc" / f"{code}.csv", index=False
        )

    lat, lon = np.meshgrid(
        np.linspace(-34, -33, 21), np.linspace(-71, -70, 21), indexing="ij"
    )
    for year, (first, last) in periods.items():
        t = pd.date_range(first, last, freq="h")
        surface = np.stack(
            [
                field([ti] * lat.size, lat.ravel(), lon.ravel()).reshape(lat.shape)
                for ti in t
            ]
        )
        levels = np.stack(
            [surface - 6.5 * k for k in range(3)], axis=1
        )  # colder going up
        xr.Dataset(
            {
                "t": (("time", "z", "y", "x"), (levels + 273.15).astype("float32")),
                "rh": (("time", "z", "y", "x"), np.full(levels.shape, 60.0, "float32")),
            },
            coords={
                "time": t,
                "latitude": (("y", "x"), lat),
                "longitude": (("y", "x"), lon),
            },
        ).to_netcdf(tmp_path / "model" / f"model_{year}.nc")

    def write(plots: dict, **extra) -> object:
        config = {
            "environment": {"output": "out"},
            "variables": {"Temperatura": "degC", "HumRel": "percent"},
            "sources": {
                "DMC": {
                    "reader": "station-per-file",
                    "path": "dmc/{site}.csv",
                    "sites": {
                        "table": "dmc/stations.csv",
                        "key": "station",
                        "id": "nombre",
                    },
                    "vars": {"Temperatura": "temperatura [degC]"},
                },
                "MODEL": {
                    "reader": "defaultgrid",
                    "path": "model/model_{year}.nc",
                    "reduce": {"z": {"isel": 0}},
                    "vars": {"Temperatura": "t [K]", "HumRel": "rh [percent]"},
                },
            },
            "plots": plots,
            **extra,
        }
        path = tmp_path / "config.yaml"
        path.write_text(yaml.safe_dump(config, sort_keys=False))
        return load_config(path)

    return write
