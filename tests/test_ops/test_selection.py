"""Selections and select: fewer places or times, the same support."""

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import Polygon

from ClimateGraph.config.selection import WhereConfig
from ClimateGraph.data.forms import Grid, Points
from ClimateGraph.ops import select
from ClimateGraph.selection import Selection, footprint

from .conftest import STATIONS, make_grid, make_points, make_rows


def where(**kwargs):
    return Selection("w", WhereConfig(**kwargs))


def test_sites_by_name():
    kept = where(sites=["Norte", "Sur"]).apply(make_points(STATIONS))
    assert list(kept.ds["site"].values) == ["Norte", "Sur"]


def test_sites_by_attribute():
    stations = make_points(STATIONS, extra={"region": [13, 13, 5]})
    assert list(where(sites={"region": 13}).apply(stations).ds["site"].values) == [
        "Norte",
        "Centro",
    ]
    with pytest.raises(ValueError, match="no station attribute 'comuna'"):
        where(sites={"comuna": "x"}).apply(stations)


def test_sites_leave_a_grid_alone():
    grid = make_grid()
    assert where(sites=["Norte"]).apply(grid) is grid


def test_polygon_masks_cells_and_drops_stations():
    box = [(-70.6, -33.45), (-70.2, -33.45), (-70.2, -33.1), (-70.6, -33.1)]
    grid = where(polygon=box).apply(make_grid())
    assert isinstance(grid, Grid) and grid.ds.sizes["y"] == 21
    assert 0 < grid.ds["PM25"].isel(time=0).notnull().sum() < 21 * 21
    assert list(where(polygon=box).apply(make_points(STATIONS)).ds["site"].values) == [
        "Norte"
    ]


def test_shapefile_by_column(tmp_path):
    frame = gpd.GeoDataFrame(
        {"region": ["Metropolitana", "Otra"]},
        geometry=[
            Polygon([(-71, -34), (-70, -34), (-70, -33.4), (-71, -33.4)]),
            Polygon([(-71, -33.4), (-70, -33.4), (-70, -33), (-71, -33)]),
        ],
        crs=4326,
    )
    frame.to_file(tmp_path / "regiones.shp")
    kept = where(
        shapefile={
            "path": tmp_path / "regiones.shp",
            "field": "region",
            "value": "Metropolitana",
        }
    ).apply(make_points(STATIONS))
    assert list(kept.ds["site"].values) == ["Centro", "Sur"]
    with pytest.raises(ValueError, match="no region = 'Nada'"):
        where(
            shapefile={
                "path": tmp_path / "regiones.shp",
                "field": "region",
                "value": "Nada",
            }
        ).apply(make_points(STATIONS))


def test_clip_to_follows_the_footprint_not_the_box():
    """A station inside the grid's lat/lon box but outside the grid is dropped."""
    grid = make_grid(rotate=30)
    lats, lons = grid.ds["latitude"].values, grid.ds["longitude"].values
    corner = (lats.max() - 0.01, lons.max() - 0.01)
    assert not footprint(grid).contains(gpd.points_from_xy([corner[1]], [corner[0]])[0])
    stations = make_points({"centro": (-33.5, -70.5), "esquina": corner})
    kept = where(clip_to="MODEL").apply(stations, clip={"MODEL": grid})
    assert list(kept.ds["site"].values) == ["centro"]


def test_constraints_intersect():
    box = [(-71, -34), (-70.4, -34), (-70.4, -33), (-71, -33)]
    kept = where(sites=["Norte", "Centro"], polygon=box).apply(make_points(STATIONS))
    assert list(kept.ds["site"].values) == ["Centro"]


def test_when():
    stations = select(
        make_points(STATIONS),
        when=["2021-06-01 00:00 .. 2021-06-01 05:00", "2021-06-02"],
    )
    assert stations.ds.sizes["time"] == 6 + 24


def test_when_on_rows_with_periods():
    start = np.array(["2021-06-01T00:00", "2021-06-01T12:00"], dtype="datetime64[ns]")
    rows = make_rows(
        n=2, periods=np.stack([start, start + np.timedelta64(6, "h")], axis=1)
    )
    assert (
        select(rows, when="2021-06-01 05:00 .. 2021-06-01 06:00").ds.sizes["obs"] == 1
    )


def test_select_both():
    kept = select(make_points(STATIONS), when="2021-06-01", where=where(sites=["Sur"]))
    assert isinstance(kept, Points) and dict(kept.ds.sizes) == {"time": 24, "site": 1}
