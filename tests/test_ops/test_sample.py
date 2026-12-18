"""sample_at: dense at sparse, checked against the analytic field."""

import numpy as np
import pandas as pd
import pytest

from ClimateGraph.data.forms import Obs, Points
from ClimateGraph.ops import sample_at
from ClimateGraph.utils.general_utils import nansum_or_nan

from .conftest import STATIONS, TIME, field, make_grid, make_points, make_rows

HALF_CELL = 10 * 0.025 + 5 * 0.025  # the field's change over half a 0.05° cell
HALF_HOUR = 0.25


class TestGridAtRows:
    def test_each_row_gets_its_cell_and_hour(self):
        rows = make_rows()
        sampled = sample_at(make_grid(), rows)
        assert isinstance(sampled, Obs) and sampled.name == "MODEL"
        truth = field(
            rows.ds["time"].values,
            rows.ds["latitude"].values,
            rows.ds["longitude"].values,
        )
        assert (
            np.nanmax(np.abs(sampled.ds["PM25"].values - truth))
            <= HALF_CELL + HALF_HOUR
        )
        assert sampled.unit("PM25") == "ug/m**3"

    def test_the_result_has_the_rows_size(self):
        assert sample_at(make_grid(), make_rows()).ds["PM25"].size == 40

    def test_same_as_sampling_the_same_places_as_stations(self):
        """A row is a station seen once: grid → Obs agrees with grid → Points."""
        rows = make_rows()
        as_stations = make_points(
            {
                f"r{i}": (la, lo)
                for i, (la, lo) in enumerate(
                    zip(
                        rows.ds["latitude"].values,
                        rows.ds["longitude"].values,
                        strict=True,
                    )
                )
            }
        )
        at_rows = sample_at(make_grid(), rows).ds["PM25"].values
        at_stations = sample_at(make_grid(), as_stations).ds["PM25"]
        elapsed = (rows.ds["time"].values - TIME[0].to_datetime64()) / np.timedelta64(
            1, "h"
        )
        # A row halfway between two hours takes the earlier one.
        hours = np.ceil(elapsed - 0.5).astype(int)
        np.testing.assert_allclose(at_rows, at_stations.values[hours, np.arange(40)])

    def test_rows_too_far_or_too_late_are_nan(self):
        rows = make_rows(n=3)
        rows.ds["latitude"].values[0] = -20.0
        rows.ds["time"].values[2] = np.datetime64("2021-06-05T00:00")
        values = sample_at(make_grid(), rows).ds["PM25"].values
        assert np.isnan(values[0]) and np.isnan(values[2]) and not np.isnan(values[1])

    def test_rows_with_periods_collapse_the_grid_over_them(self):
        start = np.array(
            ["2021-06-01T00:00", "2021-06-01T06:00"], dtype="datetime64[ns]"
        )
        periods = np.stack([start, start + np.timedelta64(6, "h")], axis=1)
        rows = make_rows(n=2, periods=periods)
        grid = make_grid()
        summed = sample_at(grid, rows, aggregate={"PM25": "sum"}).ds["PM25"].values
        nearest = sample_at(grid, make_points({"a": (-33.9, -70.9)}))
        np.testing.assert_allclose(
            summed[0], nansum_or_nan(nearest.ds["PM25"].values[0:6, 0])
        )

    def test_gaussian(self):
        rows = make_rows()
        sampled = sample_at(make_grid(), rows, method="gaussian")
        truth = field(
            rows.ds["time"].values,
            rows.ds["latitude"].values,
            rows.ds["longitude"].values,
        )
        assert np.nanmax(np.abs(sampled.ds["PM25"].values - truth)) < 1.0


class TestGridAtStations:
    def test_values_and_places(self):
        stations = make_points(STATIONS)
        sampled = sample_at(make_grid(), stations)
        assert isinstance(sampled, Points)
        assert list(sampled.ds["site"].values) == list(STATIONS)
        assert set(sampled.ds["network"].values) == {"DMC"}
        np.testing.assert_allclose(
            sampled.ds["PM25"].values, stations.ds["PM25"].values, atol=HALF_CELL
        )

    def test_a_station_off_the_grid_is_nan(self):
        sampled = sample_at(make_grid(), make_points({"lejos": (-20.0, -70.0)}))
        assert np.isnan(sampled.ds["PM25"].values).all()


class TestStationsAtRows:
    def test_mean_of_nearby_stations_within_dt(self):
        rows = make_rows(n=3)
        stations = make_points({"aqui": (-33.9, -70.9)})
        sampled = sample_at(stations, rows, radius=20_000, dt=pd.Timedelta("30min"))
        assert not np.isnan(sampled.ds["PM25"].values[0])

    def test_needs_a_radius(self):
        with pytest.raises(ValueError, match=r"match\.radius"):
            sample_at(make_points(STATIONS), make_rows())

    def test_an_accumulation_needs_the_rows_periods(self):
        with pytest.raises(ValueError, match="accumulate"):
            sample_at(
                make_points(STATIONS),
                make_rows(),
                radius=50_000,
                aggregate={"PM25": "sum"},
            )

    def test_over_periods_the_variable_aggregates(self):
        start = np.array(["2021-06-01T00:00"], dtype="datetime64[ns]")
        rows = make_rows(
            n=1, periods=np.stack([start, start + np.timedelta64(3, "h")], axis=1)
        )
        station = make_points({"aqui": (-33.9, -70.9)})
        total = (
            sample_at(station, rows, radius=20_000, aggregate={"PM25": "sum"})
            .ds["PM25"]
            .values[0]
        )
        np.testing.assert_allclose(total, station.ds["PM25"].values[0:3, 0].sum())

    def test_in_space_stations_are_averaged_not_summed(self):
        start = np.array(["2021-06-01T00:00"], dtype="datetime64[ns]")
        rows = make_rows(
            n=1, periods=np.stack([start, start + np.timedelta64(1, "h")], axis=1)
        )
        two = make_points({"a": (-33.9, -70.9), "b": (-33.9, -70.9)})
        one = make_points({"a": (-33.9, -70.9)})
        kwargs = {"radius": 20_000, "aggregate": {"PM25": "sum"}}
        np.testing.assert_allclose(
            sample_at(two, rows, **kwargs).ds["PM25"],
            sample_at(one, rows, **kwargs).ds["PM25"],
        )


def test_stations_paired_to_stations():
    near = make_points({"a2": (-33.2001, -70.3001)}, name="SINCA")
    paired = sample_at(near, make_points(STATIONS), radius=1_000)
    assert list(paired.ds["site"].values) == list(STATIONS)
    assert not np.isnan(paired.ds["PM25"].sel(site="Norte")).any()
    assert np.isnan(paired.ds["PM25"].sel(site="Sur")).all()


@pytest.mark.parametrize(
    ("source", "support"),
    [
        (lambda: make_points(STATIONS), make_grid),
        (make_rows, lambda: make_points(STATIONS)),
        (make_grid, make_grid),
    ],
)
def test_sparse_is_never_sampled_at_dense(source, support):
    with pytest.raises(ValueError):
        sample_at(source(), support())
