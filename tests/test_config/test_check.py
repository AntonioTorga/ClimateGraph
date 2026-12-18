"""Checks that read the disk, and the figure count."""

import pandas as pd
import pytest

from ClimateGraph.config import validate
from ClimateGraph.config.check import check_files, figure_count


@pytest.fixture
def stations(tmp_path):
    """A station table, and data files for two of its three stations."""
    folder = tmp_path / "dmc"
    folder.mkdir()
    pd.DataFrame(
        {
            "station": [330020, 330030, 330019],
            "nombre": ["Quinta Normal", "Pudahuel", "Cerrillos"],
            "region": [13, 13, 5],
            "latitud": [-33.44, -33.39, -33.49],
            "longitud": [-70.68, -70.79, -70.71],
        }
    ).to_csv(folder / "stations.csv", index=False)
    for code in (330020, 330030):
        (folder / f"{code}.csv").write_text("timestamp,temperatura\n")
    return folder


@pytest.fixture
def cfg_dict(base, stations, tmp_path):
    (tmp_path / "wrf_2018").mkdir()
    (tmp_path / "wrf_2018" / "wrfout_d02_2018-01-01").write_text("")
    base["sources"]["WRF"]["path"] = str(tmp_path / "wrf_{year}/wrfout_d02_{year}-*")
    base["sources"]["DMC"] = {
        "reader": "station-per-file",
        "path": str(stations / "{site}.csv"),
        "sites": {
            "table": str(stations / "stations.csv"),
            "key": "station",
            "id": "nombre",
        },
        "vars": {"Temperatura": "temperatura [degC]"},
    }
    return base


def problems(cfg_dict):
    return [str(i) for i in check_files(validate(cfg_dict))]


class TestFiles:
    def test_clean(self, cfg_dict):
        assert problems(cfg_dict) == []

    def test_missing_files(self, cfg_dict, tmp_path):
        cfg_dict["sources"]["WRF"]["path"] = str(tmp_path / "nowhere/*.nc")
        assert any("sources.WRF.path: no file matches" in p for p in problems(cfg_dict))

    def test_missing_id_column(self, cfg_dict):
        cfg_dict["sources"]["DMC"]["sites"]["id"] = "name"
        assert any("sites.id 'name' is not a column" in p for p in problems(cfg_dict))

    def test_duplicate_ids(self, cfg_dict, stations):
        table = pd.read_csv(stations / "stations.csv")
        table.loc[2, "nombre"] = "Pudahuel"
        table.to_csv(stations / "stations.csv", index=False)
        assert any(
            "names more than one station: ['Pudahuel']" in p for p in problems(cfg_dict)
        )


class TestWhereSites:
    def plot_on(self, cfg_dict, sites):
        cfg_dict["where"] = {"w": {"sites": sites}}
        cfg_dict["plots"]["serie"].update(where="w", per=["site"])

    def test_by_id_or_key(self, cfg_dict):
        self.plot_on(cfg_dict, ["Quinta Normal", 330030])
        assert problems(cfg_dict) == []

    def test_unknown_station_with_suggestions(self, cfg_dict):
        self.plot_on(cfg_dict, ["Quinta Normall"])
        (problem,) = problems(cfg_dict)
        assert "no station 'Quinta Normall'" in problem
        assert "Quinta Normal" in problem

    def test_attribute_column_must_exist(self, cfg_dict):
        self.plot_on(cfg_dict, {"comuna": "Santiago"})
        assert any(
            "['comuna'] not a column of DMC's table" in p for p in problems(cfg_dict)
        )


class TestFigureCount:
    def count(self, cfg_dict, plot="serie"):
        cfg = validate(cfg_dict)
        return figure_count(cfg, cfg.plots[plot])

    def test_without_fan_out(self, cfg_dict):
        assert self.count(cfg_dict) == 1

    def test_vars_and_when_lists(self, cfg_dict):
        cfg_dict["sources"]["DMC"]["vars"]["PM25"] = "pm25 [ug/m**3]"
        cfg_dict["plots"]["serie"].update(
            vars=["Temperatura", "PM25"], when=["2018", "2019"]
        )
        assert self.count(cfg_dict) == 4

    def test_per_site_counts_stations_with_files(self, cfg_dict):
        cfg_dict["plots"]["serie"]["per"] = ["site"]
        assert self.count(cfg_dict) == 2

    def test_per_site_under_a_list(self, cfg_dict):
        cfg_dict["where"] = {"w": {"sites": ["Quinta Normal"]}}
        cfg_dict["plots"]["serie"].update(where="w", per=["site"])
        assert self.count(cfg_dict) == 1

    def test_per_site_under_an_attribute(self, cfg_dict):
        cfg_dict["where"] = {
            "rm": {"sites": {"region": 13}},
            "v": {"sites": {"region": 5}},
        }
        cfg_dict["plots"]["serie"].update(where=["rm", "v"], per=["site"])
        # Cerrillos is region 5 but has no file.
        assert self.count(cfg_dict) == 2

    def test_support_only_source(self, cfg_dict):
        cfg_dict["plots"]["serie"].update(
            compare=["WRF"], per=["site"], match={"onto": "DMC"}
        )
        assert self.count(cfg_dict) == 2

    def test_unknown_without_a_table(self, base):
        base["plots"]["serie"]["per"] = ["site"]
        cfg = validate(base)
        assert figure_count(cfg, cfg.plots["serie"]) is None
