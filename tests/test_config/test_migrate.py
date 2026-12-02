"""Translating v1 control files into v2."""

import logging
from pathlib import Path

import pandas as pd
import pytest
import yaml

from ClimateGraph.config import validate
from ClimateGraph.config.check import figure_count
from ClimateGraph.config.load import _resolve_paths, deep_merge
from ClimateGraph.config.migrate import V1_RADIUS, MigrationError, migrate, migrate_file

REPO = Path(__file__).resolve().parents[2]
SHIPPED = sorted((REPO / "test_data" / "configs").glob("*.yaml")) + sorted(
    (REPO / "docs" / "examples" / "configs").glob("*.yaml")
)

V1 = {
    "analysis": {"output_path": "./out", "debug": True},
    "data": {
        "DMC": {
            "topology": "PointSurface",
            "reader": "DMC",
            "path": "/data/dmc.nc",
            "vars": {"Temperatura": {"name": "temperatura", "unit": "degC"}},
        },
        "WRF": {
            "topology": "RegularGrid",
            "reader": "wrf",
            "path": "/data/wrf-*.nc",
            "vars": {
                "Temperatura": {"name": "T2", "unit": "kelvin"},
                "U10": {"name": "U10"},
                "Viento": {"operation": "U10 * 2", "unit": "m/s"},
            },
            "dim_reduce": {"z": {"method": "isel", "value": 0}},
            "time_offset": -3,
            "engine": "h5netcdf",
        },
    },
    "domains": {
        "RM": {
            "type": "attr",
            "field_name": "region",
            "field_value": 13,
            "resample_to": "DMC",
        },
        "est": {
            "type": "attr",
            "field_name": "site",
            "field_value": ["190", "191"],
            "one_for_each": True,
            "resample_to": "DMC",
            "radius_of_influence": 10000,
        },
    },
    "plots": {
        "ts": {
            "type": "timeseries",
            "data": ["DMC", "WRF"],
            "domains": ["RM"],
            "time": "1/1/2019 - 1/2/2019",
            "vars": {"Temperatura": "degC"},
            "title": "{domain} {var}",
            "figsize": [12, 4],
            "reduction_method": "mean",
        },
        "por_estacion": {
            "type": "timeseries",
            "data": ["DMC", "WRF"],
            "domains": ["est"],
            "vars": {"Temperatura": "degC"},
            "filename": "est-{domain}-{time}",
        },
    },
}


def run(v1=V1, cwd=Path("/runs"), dest=Path("/runs")):
    return migrate(v1, cwd, dest)


def plot_of(result, name):
    """A translated plot with ``plots.defaults`` merged under it."""
    plots = result.config["plots"]
    return deep_merge(plots.get("defaults", {}), plots[name])


class TestTranslation:
    def test_environment(self):
        env = run().config["environment"]
        assert env == {"output": "out", "log": "debug"}

    def test_sources(self):
        sources = run().config["sources"]
        assert sources["DMC"] == {
            "reader": "DMC",
            "path": "/data/dmc.nc",
            "vars": {"Temperatura": "temperatura [degC]"},
        }
        wrf = sources["WRF"]
        assert wrf["vars"] == {
            "Temperatura": "T2 [kelvin]",
            "U10": "U10",
            "Viento": "= U10 * 2 [m/s]",
        }
        assert wrf["reduce"] == {"z": {"isel": 0}}
        assert wrf["read"] == {"time_offset": -3, "open_engine": "h5netcdf"}

    def test_domains_become_where_and_match(self):
        result = run()
        assert result.config["where"] == {
            "RM": {"sites": {"region": 13}},
            "est": {"sites": ["190", "191"]},
        }
        ts = plot_of(result, "ts")
        assert ts["compare"] == ["DMC", "WRF"]
        # v1 resampled with its 50 km default; v2 would derive another radius.
        assert ts["match"] == {"radius": V1_RADIUS, "cosample": False}
        assert ts["where"] == "RM"
        per_station = plot_of(result, "por_estacion")
        assert per_station["per"] == ["site"]
        # v1 never co-sampled, so the translation says so.
        assert per_station["match"] == {"radius": 10000, "cosample": False}

    def test_comparing_without_a_domain_is_not_cosampled(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["plots"]["libre"] = {
            "type": "timeseries",
            "data": ["DMC", "WRF"],
            "vars": {"Temperatura": "degC"},
        }
        result = run(v1)
        assert plot_of(result, "libre")["match"] == {"support": "own"}
        assert any("plots.libre: v1 averaged" in w for w in result.warnings)

    def test_plot_fields(self):
        ts = plot_of(run(), "ts")
        assert ts["when"] == "1/1/2019 - 1/2/2019"
        assert ts["vars"] == ["Temperatura"]
        assert ts["style"] == {"figsize": [12, 4]}
        assert ts["title"] == "{where} {var}"
        assert "reduction_method" not in ts
        assert plot_of(run(), "por_estacion")["filename"] == "est-{site}-{when}"

    def test_catalog(self):
        assert run().config["variables"] == {"Temperatura": "degC"}

    def test_the_result_validates(self):
        validate(run().config)

    def test_resample_onto_an_undrawn_source(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["plots"]["ts"]["data"] = ["WRF"]
        ts = plot_of(run(v1), "ts")
        assert ts["compare"] == ["WRF"]
        assert ts["match"]["onto"] == "DMC"

    def test_resample_onto_the_grid(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["domains"]["RM"]["resample_to"] = "WRF"
        assert plot_of(run(v1), "ts")["match"]["onto"] == "WRF"

    def test_one_for_each_on_an_attribute_fans_out_where(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["domains"]["RM"].update(field_value=[13, 5], one_for_each=True)
        result = run(v1)
        assert plot_of(result, "ts")["where"] == ["RM__13", "RM__5"]
        assert result.config["where"]["RM__5"] == {"sites": {"region": 5}}


class TestDropsAndFailures:
    def test_ignored_keys_are_warned(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["data"]["WRF"]["cache_dir"] = "/c"
        v1["plots"]["ts"]["color"] = "red"
        warnings = run(v1).warnings
        assert "data.WRF.cache_dir: dropped; v1 ignored it." in warnings
        assert "plots.ts.color: dropped; v1 ignored it." in warnings

    def test_a_key_the_type_does_not_have(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["plots"]["so"] = {
            "type": "spatial-overlay",
            "base": "WRF",
            "superposed": "DMC",
            "vars": ["Temperatura"],
            "markersize": 110,
        }
        result = run(v1)
        assert "markersize" not in plot_of(result, "so")
        assert any("so.markersize: dropped" in w for w in result.warnings)

    def test_shapefile_cannot_be_translated(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["domains"]["shp"] = {
            "type": "shapefile",
            "path": "r.shp",
            "field_value": "Metropolitana",
        }
        with pytest.raises(MigrationError, match="region's index"):
            run(v1)

    def test_a_map_on_another_geometry_cannot_be_translated(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["plots"]["m"] = {
            "type": "spatial-map",
            "data": "WRF",
            "domains": ["RM"],
            "vars": ["Temperatura"],
        }
        with pytest.raises(
            MigrationError, match="map drawn on another source's geometry"
        ):
            run(v1)


class TestTidying:
    def test_relative_paths_follow_the_new_file(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["data"]["DMC"]["path"] = "./test_data/data/dmc.nc"
        result = migrate(v1, Path("/repo"), Path("/repo/test_data/configs"))
        assert result.config["sources"]["DMC"]["path"] == "../data/dmc.nc"

    def test_station_files_become_a_template(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        v1["data"]["DMC"] = {
            "topology": "PointSurface",
            "reader": "station-per-file",
            "path": ["/d/190.csv", "/d/191.csv"],
            "metadata": "/d/stations.csv",
            "station_key": "station",
            "vars": {"Temperatura": {"name": "temperatura", "unit": "degC"}},
        }
        v1["plots"] = {"p": v1["plots"]["por_estacion"]}
        source = run(v1).config["sources"]["DMC"]
        assert source["path"] == "/d/{site}.csv"
        assert source["sites"] == {"table": "/d/stations.csv", "key": "station"}

    def test_shared_figure_settings_move_to_the_environment(self):
        v1 = yaml.safe_load(yaml.safe_dump(V1))
        for plot in v1["plots"].values():
            plot.update(dpi=110, format="png")
        result = run(v1).config
        assert result["environment"]["figure"] == {"format": "png", "dpi": 110}

    def test_shared_plot_keys_move_to_defaults(self):
        plots = run().config["plots"]
        assert plots["defaults"]["type"] == "timeseries"
        assert plots["defaults"]["compare"] == ["DMC", "WRF"]
        assert "compare" not in plots["ts"]


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.name)
def test_shipped_configs_migrate_and_validate(path):
    result = migrate_file(path, cwd=REPO)
    data = result.config
    _resolve_paths(data, path.parent)
    validate(data)


@pytest.mark.slow
@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.name)
def test_same_figure_count_as_v1(path, monkeypatch):
    from ClimateGraph.utils.parser import Parser

    monkeypatch.chdir(REPO)
    logging.disable(logging.WARNING)
    try:
        _, _, plots, _ = Parser.parse_control(path)
    except ValueError:
        pytest.skip("v1 cannot read this config here (its data is elsewhere)")
    finally:
        logging.disable(logging.NOTSET)
    data = migrate_file(path, cwd=REPO).config
    _resolve_paths(data, path.parent)
    cfg = validate(data)
    assert {n: figure_count(cfg, p) for n, p in cfg.plots.items()} == {
        n: p.expected_figures() for n, p in plots.items()
    }


def test_points_domains_count_like_v1(tmp_path, monkeypatch):
    """A one_for_each points domain opens one figure per point, in v1 and in v2."""
    from ClimateGraph.utils.parser import Parser

    pd.DataFrame(
        {
            "name": ["a", "b", "c"],
            "lat": [-33.0, -33.5, -34.0],
            "lon": [-70.0, -70.5, -71.0],
        }
    ).to_csv(tmp_path / "pts.csv", index=False)
    model = REPO / "docs" / "examples" / "data" / "model.nc"
    v1 = {
        "analysis": {"output_path": str(tmp_path / "out")},
        "data": {
            "M": {
                "topology": "RegularGrid",
                "reader": "defaultgrid",
                "path": str(model),
                "vars": {"PM25": {"name": "pm25", "unit": "ug/m**3"}},
            }
        },
        "domains": {
            "pts": {
                "type": "points",
                "path": str(tmp_path / "pts.csv"),
                "one_for_each": True,
            }
        },
        "plots": {
            "p": {
                "type": "timeseries",
                "data": ["M"],
                "domains": ["pts"],
                "vars": {"PM25": "ug/m**3"},
            }
        },
    }
    (tmp_path / "v1.yaml").write_text(yaml.safe_dump(v1))
    monkeypatch.chdir(tmp_path)
    _, _, plots, _ = Parser.parse_control(tmp_path / "v1.yaml")
    cfg = validate(migrate_file(tmp_path / "v1.yaml", cwd=tmp_path).config)
    plot = cfg.plots["p"]
    assert plot.compare == ["pts", "M"]
    assert plot.match.onto == "pts"
    assert figure_count(cfg, plot) == plots["p"].expected_figures() == 3
