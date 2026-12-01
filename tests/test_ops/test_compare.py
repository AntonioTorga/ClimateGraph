"""Comparison: the support rule, units, co-sampling."""

import numpy as np
import pytest

from ClimateGraph.config.plots import MatchConfig
from ClimateGraph.data.forms import Obs, Points
from ClimateGraph.ops import Comparison

from .conftest import STATIONS, make_grid, make_points, make_rows


def test_rows_are_the_support():
    out = Comparison(["MOVIL", "MODEL"]).apply(
        {"MOVIL": make_rows(), "MODEL": make_grid()}
    )
    assert isinstance(out["MODEL"], Obs) and out["MODEL"].ds.sizes["obs"] == 40
    assert out["MOVIL"].ds.sizes["obs"] == 40


def test_stations_are_the_support():
    out = Comparison(["DMC", "MODEL"]).apply(
        {"DMC": make_points(STATIONS), "MODEL": make_grid()}
    )
    assert isinstance(out["MODEL"], Points) and list(
        out["MODEL"].ds["site"].values
    ) == list(STATIONS)


def test_two_networks_and_a_grid_lose_no_station():
    dmc = make_points(
        {"Pudahuel": (-33.44, -70.75), "Quinta Normal": (-33.44, -70.68)}, name="DMC"
    )
    sinca = make_points(
        {"Pudahuel": (-33.43, -70.74), "Las Condes": (-33.37, -70.52)}, name="SINCA"
    )
    out = Comparison(["DMC", "SINCA", "MODEL"]).apply(
        {"DMC": dmc, "SINCA": sinca, "MODEL": make_grid()}
    )
    sites = list(out["MODEL"].ds["site"].values)
    assert sorted(sites) == sorted(
        ["Pudahuel (DMC)", "Quinta Normal", "Pudahuel (SINCA)", "Las Condes"]
    )
    assert list(out["SINCA"].ds["site"].values) == ["Pudahuel (SINCA)", "Las Condes"]
    assert set(out["MODEL"].ds["network"].values) == {"DMC", "SINCA"}


def test_the_coarsest_grid_is_the_support():
    out = Comparison(["FINE", "COARSE"]).apply(
        {"FINE": make_grid(n=21, name="FINE"), "COARSE": make_grid(n=6, name="COARSE")}
    )
    assert out["FINE"].ds["PM25"].shape == (48, 6, 6)


def test_onto_a_source_not_drawn():
    out = Comparison(["MODEL"], MatchConfig(onto="DMC")).apply(
        {"MODEL": make_grid(), "DMC": make_points(STATIONS)}
    )
    assert list(out) == ["MODEL"]
    assert isinstance(out["MODEL"], Points)


def test_units_meet_before_comparing():
    kelvin = make_grid(unit="K")
    kelvin.ds["PM25"].values[...] += 273.15
    out = Comparison(["DMC", "MODEL"], units={"PM25": "degC"}).apply(
        {"DMC": make_points(STATIONS, unit="degC"), "MODEL": kelvin}
    )
    bias = float((out["MODEL"].ds["PM25"] - out["DMC"].ds["PM25"]).mean())
    assert abs(bias) < 0.5
    assert out["MODEL"].unit("PM25") == "degC"


def test_cosampling_masks_the_dense_side():
    stations = make_points(STATIONS)
    stations.ds["PM25"][0:5, 0] = np.nan
    out = Comparison(["DMC", "MODEL"]).apply({"DMC": stations, "MODEL": make_grid()})
    assert out["MODEL"].ds["PM25"][0:5, 0].isnull().all()
    off = Comparison(["DMC", "MODEL"], MatchConfig(cosample=False)).apply(
        {"DMC": stations, "MODEL": make_grid()}
    )
    assert off["MODEL"].ds["PM25"][0:5, 0].notnull().all()
    assert "not co-sampled with DMC" in off["MODEL"].history[-1]


def test_rows_with_rows_is_not_yet():
    with pytest.raises(NotImplementedError, match="rows with rows"):
        Comparison(["A", "B"]).apply(
            {"A": make_rows(name="A"), "B": make_rows(name="B")}
        )
