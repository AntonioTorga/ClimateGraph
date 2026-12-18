"""regrid, bin_rows, mask_like, aggregate_time and reduce."""

import numpy as np
import pytest

from ClimateGraph.data.forms import Grid, Points, Reduced
from ClimateGraph.ops import aggregate_time, bin_rows, mask_like, reduce, regrid

from .conftest import STATIONS, TIME, make_grid, make_points, make_rows


class TestRegrid:
    def test_fine_onto_coarse_averages(self):
        fine, coarse = make_grid(n=21), make_grid(n=6)
        out = regrid(fine, coarse)
        assert isinstance(out, Grid) and out.ds["PM25"].shape == (48, 6, 6)
        # The field is linear, so a cell's mean is its centre's value.
        np.testing.assert_allclose(
            out.ds["PM25"].values[:, 2:4, 2:4],
            coarse.ds["PM25"].values[:, 2:4, 2:4],
            atol=0.3,
        )

    def test_coarse_onto_fine_takes_the_nearest(self):
        out = regrid(make_grid(n=6), make_grid(n=21))
        assert out.ds["PM25"].shape == (48, 21, 21) and out.ds["PM25"].notnull().all()


def test_bin_rows_counts_and_means():
    grid = bin_rows(make_rows(), make_grid(), "D")
    assert grid.ds.sizes["time"] == 1
    assert int(grid.ds["PM25_count"].sum()) == 40
    assert np.nanmax(grid.ds["PM25"].values) > np.nanmin(grid.ds["PM25"].values)


class TestMask:
    def test_masks_where_the_other_has_nothing(self):
        stations = make_points(STATIONS)
        model = make_points(STATIONS, name="MODEL")
        stations.ds["PM25"][5:10, 0] = np.nan
        masked = mask_like(model, stations)
        assert (
            masked.ds["PM25"][5:10, 0].isnull().all()
            and masked.ds["PM25"][5:10, 1].notnull().all()
        )

    def test_different_time_steps(self):
        quarter = make_points(
            STATIONS,
            times=np.arange(
                "2021-06-01T00:00", "2021-06-03T00:00", 15, dtype="datetime64[m]"
            ).astype("datetime64[ns]"),
        )
        quarter.ds["PM25"][: 4 * 6, :] = np.nan
        masked = mask_like(make_points(STATIONS, name="MODEL"), quarter)
        assert (
            masked.ds["PM25"][:6].isnull().all()
            and masked.ds["PM25"][7:].notnull().all()
        )

    def test_needs_one_support(self):
        with pytest.raises(ValueError, match="one support"):
            mask_like(make_grid(), make_points(STATIONS))


class TestAggregate:
    def test_sum_keeps_count_and_method(self):
        stations = make_points(STATIONS)
        stations.ds["PM25"][0:12, 0] = np.nan
        daily = aggregate_time(stations, "D", {"PM25": "sum"})
        assert isinstance(daily, Points)
        np.testing.assert_allclose(
            daily.ds["PM25"].values[0, 0],
            np.nansum(stations.ds["PM25"].values[0:24, 0]),
        )
        assert int(daily.ds["PM25_count"].values[0, 0]) == 12
        assert daily.ds["PM25"].attrs["cell_methods"] == "time: sum"
        assert daily.unit("PM25") == "ug/m**3"

    def test_a_bucket_with_nothing_is_nan_not_zero(self):
        stations = make_points(STATIONS)
        stations.ds["PM25"][0:24, 0] = np.nan
        assert np.isnan(
            aggregate_time(stations, "D", {"PM25": "sum"}).ds["PM25"].values[0, 0]
        )

    def test_mean_by_default(self):
        daily = aggregate_time(make_points(STATIONS), "D")
        np.testing.assert_allclose(
            daily.ds["PM25"].values[0, 0],
            make_points(STATIONS).ds["PM25"].values[0:24, 0].mean(),
        )

    def test_rows_need_bin_first(self):
        with pytest.raises(ValueError, match="bin them"):
            aggregate_time(make_rows(), "D")


def test_reduce_over_places_is_reduced():
    series = reduce(make_points(STATIONS), {"site": "mean"})
    assert isinstance(series, Reduced) and series.ds["PM25"].dims == ("time",)
    assert series.unit("PM25") == "ug/m**3"
    assert isinstance(reduce(make_grid(), {"time": {"isel": 0}}), Grid)
    assert TIME.size == 48
