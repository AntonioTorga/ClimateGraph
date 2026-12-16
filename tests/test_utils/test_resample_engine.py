"""The resample engine: neighbours, weights, and moving values along them."""

import numpy as np
import pytest
import xarray as xr
from pyresample.geometry import SwathDefinition

from ClimateGraph.utils.resample_engine import (
    PyresampleEngine,
    ResampleEngine,
    get_engine,
)

# A 3 x 4 grid, about 11 km between cells, and three places: on a cell, between
# two cells, and far from the grid.
LAT, LON = np.meshgrid(
    np.array([-33.0, -33.1, -33.2]),
    np.array([-70.0, -70.1, -70.2, -70.3]),
    indexing="ij",
)
GRID = SwathDefinition(lons=LON, lats=LAT)
PLACES = SwathDefinition(
    lons=np.array([-70.1, -70.25, -60.0]), lats=np.array([-33.1, -33.0, -20.0])
)
VALUES = np.arange(12.0).reshape(3, 4)


def _field() -> xr.DataArray:
    return xr.DataArray(VALUES, dims=("y", "x")).stack(cell=("y", "x"))


@pytest.fixture
def engine():
    return PyresampleEngine()


def test_the_shared_engine_answers_to_its_alias():
    assert get_engine() is get_engine("pyresample") is get_engine("PyresampleEngine")
    assert isinstance(get_engine(), ResampleEngine)


def test_nearest_is_minus_one_beyond_the_radius(engine):
    assert engine.nearest(GRID, PLACES, 20_000).tolist() == [5, 2, -1]


def test_a_search_is_kept(engine, monkeypatch):
    calls = []
    search = engine._search
    monkeypatch.setattr(engine, "_search", lambda *a: calls.append(1) or search(*a))
    engine.nearest(GRID, PLACES, 20_000)
    engine.nearest(GRID, PLACES, 20_000)
    assert len(calls) == 1
    engine.nearest(GRID, PLACES, 30_000)
    assert len(calls) == 2


def test_gather_takes_the_nearest_and_blanks_what_has_none(engine):
    index, weights = engine.weighted(GRID, PLACES, 20_000)
    assert weights is None
    out = engine.gather(_field(), index, dims=("site",))
    assert out.dims == ("site",)
    assert "cell" not in out.coords
    np.testing.assert_array_equal(out.values, [5.0, 2.0, np.nan])


def test_gather_weighs_and_skips_nan_neighbours(engine):
    index = np.array([[0, 1], [2, -1], [-1, -1]])
    weights = np.array([[1.0, 3.0], [1.0, 0.0], [0.0, 0.0]])
    field = _field().copy()
    out = engine.gather(field, index, weights)
    np.testing.assert_allclose(out.values, [0.75, 2.0, np.nan])
    field[1] = np.nan
    out = engine.gather(field, index, weights)
    np.testing.assert_allclose(out.values, [0.0, 2.0, np.nan])


def test_gaussian_weights_fall_with_distance(engine):
    index, weights = engine.weighted(GRID, PLACES, 50_000, "gaussian", sigma=10_000)
    first = weights[0][index[0] >= 0]
    assert first[0] == pytest.approx(1.0)
    assert np.all(np.diff(first) <= 0)
    assert np.all(weights[2] == 0)


def test_gaussian_needs_sigma_and_methods_are_checked(engine):
    with pytest.raises(ValueError, match="sigma"):
        engine.weighted(GRID, PLACES, 20_000, "gaussian")
    with pytest.raises(ValueError, match="nearest or gaussian"):
        engine.weighted(GRID, PLACES, 20_000, "bilinear")


def test_gather_indexes_time_with_the_places():
    field = xr.DataArray(
        np.stack([VALUES, VALUES + 100]), dims=("time", "y", "x")
    ).stack(cell=("y", "x"))
    index = np.array([[0], [5]])
    out = ResampleEngine.gather(
        field, index, dims=("obs",), time=xr.DataArray([1, 0], dims="obs")
    )
    np.testing.assert_array_equal(out.values, [100.0, 5.0])


def test_gather_onto_a_grid_shape():
    index = np.array([[11], [0], [-1], [5]])
    out = ResampleEngine.gather(_field(), index, dims=("y", "x"), shape=(2, 2))
    assert out.dims == ("y", "x")
    np.testing.assert_array_equal(out.values, [[11.0, 0.0], [np.nan, 5.0]])


def test_average_into_means_each_target_and_blanks_the_empty():
    # Cells 0-5 fall in target 0, 6-10 in target 2, 11 nowhere; target 1 gets none.
    target = np.array([0] * 6 + [2] * 5 + [-1])
    field = _field().expand_dims(time=[np.datetime64("2021-06-01")])
    field.attrs["units"] = "ug/m**3"
    out = ResampleEngine.average_into(field, target, shape=(1, 3))
    assert out.dims == ("time", "y", "x")
    assert "time" in out.coords and out.attrs["units"] == "ug/m**3"
    np.testing.assert_allclose(out.values[0, 0], [2.5, np.nan, 8.0])
