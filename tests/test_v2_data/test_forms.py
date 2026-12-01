"""The three forms: what each requires and what each gives."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from ClimateGraph.data.forms import Grid, Obs, Points, form_kind

TIME = pd.date_range("2021-01-01", periods=3, freq="D")


def points_ds(network=True):
    coords = {
        "time": TIME,
        "site": ["a", "b"],
        "latitude": ("site", [-33.0, -34.0]),
        "longitude": ("site", [-70.0, -71.0]),
    }
    if network:
        coords["network"] = ("site", ["DMC", "DMC"])
    return xr.Dataset(
        {"T": (("time", "site"), [[1.0, np.nan], [2.0, 3.0], [np.nan, np.nan]])},
        coords=coords,
    )


def grid_ds():
    lat, lon = np.meshgrid(
        np.linspace(-34, -33, 3), np.linspace(-71, -70, 4), indexing="ij"
    )
    return xr.Dataset(
        {"T": (("time", "y", "x"), np.zeros((3, 3, 4)), {"units": "K"})},
        coords={
            "time": TIME,
            "latitude": (("y", "x"), lat),
            "longitude": (("y", "x"), lon),
        },
    )


class TestGrid:
    def test_what_it_gives(self):
        grid = Grid(grid_ds(), "WRF")
        assert grid.geometry.shape == (3, 4)
        assert grid.time_extent == (TIME[0], TIME[-1])
        assert grid.unit("T") == "K"
        assert grid.variables == ["T"]

    def test_needs_cells(self):
        with pytest.raises(ValueError, match="needs dimension"):
            Grid(points_ds(), "X")

    def test_is_never_unfolded_into_rows(self):
        with pytest.raises(NotImplementedError, match="never unfolded"):
            Grid(grid_ds(), "WRF").to_obs()


class TestPoints:
    def test_needs_a_network(self):
        with pytest.raises(ValueError, match="network"):
            Points(points_ds(network=False), "DMC")

    def test_unfolds_into_the_rows_with_values(self):
        rows = Points(points_ds(), "DMC").to_obs()
        assert isinstance(rows, Obs)
        assert rows.ds.sizes["obs"] == 3
        assert list(rows.ds["site"].values) == ["a", "a", "b"]
        assert list(rows.ds["T"].values) == [1.0, 2.0, 3.0]
        assert rows.ds["latitude"].dims == ("obs",)


class TestObs:
    def test_needs_time_per_row(self):
        ds = xr.Dataset(
            {"v": ("obs", [1.0])},
            coords={"latitude": ("obs", [0.0]), "longitude": ("obs", [0.0])},
        )
        with pytest.raises(ValueError, match="'time'"):
            Obs(ds, "M")

    def test_is_its_own_rows(self):
        rows = Points(points_ds(), "DMC").to_obs()
        assert rows.to_obs() is rows


def test_form_of_each_topology():
    assert [form_kind(t) for t in ("RegularGrid", "PointSurface", "Obs")] == [
        "grid",
        "points",
        "obs",
    ]
