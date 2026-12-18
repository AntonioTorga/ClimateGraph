"""The neighbour search is kept per pair of geometries."""

from pyresample import kd_tree

from ClimateGraph.ops import Comparison, sample_at

from .conftest import STATIONS, make_grid, make_points


def test_built_once_for_many_stations_and_plots(monkeypatch):
    calls = []
    original = kd_tree.get_neighbour_info

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(kd_tree, "get_neighbour_info", counting)
    grid, stations = make_grid(), make_points(STATIONS)
    for _ in range(10):
        sample_at(grid, stations)
        Comparison(["DMC", "MODEL"]).apply({"DMC": stations, "MODEL": grid})
    assert len(calls) == 1
