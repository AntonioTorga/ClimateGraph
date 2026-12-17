"""The planner: one read per source, shared steps, figures as layers."""

import logging

import numpy as np
import pandas as pd
import xarray as xr
import yaml

from ClimateGraph.config import load_config
from ClimateGraph.config.plots import CustomPlot
from ClimateGraph.products import build, describe, needs_of, run

from .conftest import STATIONS, field

MONTHLY_AND_YEARLY = {
    "defaults": {
        "type": "timeseries",
        "compare": ["DMC", "MODEL"],
        "per": ["site"],
        "when": "2018-01 .. 2018-03",
        "vars": ["Temperatura"],
    },
    "mensual": {"timestep": "month"},
    "anual": {"timestep": "year"},
}


def test_one_read_per_source_and_one_comparison(project):
    plan = build(project(MONTHLY_AND_YEARLY))
    counts = {op: len(plan.graph.of(op)) for op in ("ingest", "compare", "aggregate")}
    assert counts == {"ingest": 2, "compare": 1, "aggregate": 4}


def test_a_source_reads_the_union_of_its_uses(project):
    cfg = project(
        {
            "defaults": {
                "type": "timeseries",
                "compare": ["DMC", "MODEL"],
                "vars": ["Temperatura"],
            },
            "a": {"when": "2018-01", "where": "norte"},
            "b": {"when": "2019-06", "where": "sur"},
        },
        where={"norte": {"sites": ["Pudahuel"]}, "sur": {"sites": [330019]}},
    )
    plan = build(cfg)
    assert plan.reads["DMC"] == {
        "vars": ["Temperatura"],
        "when": ["2018-01", "2019-06"],
        "sites": ["330019", "330030"],
    }
    assert plan.reads["MODEL"]["sites"] is None


def test_figures_open_per_station(project):
    figures = run(build(project(MONTHLY_AND_YEARLY)))
    assert len(figures) == 2 * len(STATIONS)
    figure = next(
        f for f in figures if f.plot == "mensual" and f.slot["site"] == "Quinta Normal"
    )
    assert figure.type == "timeseries" and figure.slot["network"] == "DMC"
    assert [layer.need.label for layer in figure.layers] == ["DMC", "MODEL"]
    station, model = (layer.data["value"] for layer in figure.layers)
    assert station.dims == ("time",) and station.sizes["time"] == 3
    assert model.attrs["units"] == "degC"
    # The model's surface, sampled at the station, matches the station within half a cell.
    np.testing.assert_allclose(model.values, station.values, atol=0.4)


def test_figures_open_per_station_with_numeric_ids(project, tmp_path):
    """A network whose file numbers its stations opens one figure per station too."""
    time = pd.date_range("2018-01-01", "2018-01-31 23:00", freq="h")
    lats, lons = [-33.44, -33.39], [-70.68, -70.79]
    values = np.stack(
        [
            field(time, np.full(len(time), a), np.full(len(time), o))
            for a, o in zip(lats, lons, strict=True)
        ],
        axis=1,
    )
    xr.Dataset(
        {"temperatura": (("time", "site"), values)},
        coords={
            "time": time,
            "site": [7, 21],
            "latitude": ("site", lats),
            "longitude": ("site", lons),
        },
    ).to_netcdf(tmp_path / "net.nc")
    config = {
        "environment": {"output": "out"},
        "variables": {"Temperatura": "degC"},
        "sources": {
            "NET": {
                "reader": "defaultpointsurface",
                "path": "net.nc",
                "vars": {"Temperatura": "temperatura [degC]"},
            },
            "MODEL": {
                "reader": "defaultgrid",
                "path": "model/model_{year}.nc",
                "reduce": {"z": {"isel": 0}},
                "vars": {"Temperatura": "t [K]"},
            },
        },
        "plots": {
            "ts": {
                "type": "timeseries",
                "compare": ["NET", "MODEL"],
                "per": ["site"],
                "when": "2018-01",
            }
        },
    }
    path = tmp_path / "numeric.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    figures = run(build(load_config(path)))
    assert sorted(f.slot["site"] for f in figures) == ["21", "7"]
    assert all(len(f.layers) == 2 for f in figures)


def test_a_figure_with_nothing_to_draw_is_skipped(project, caplog, tmp_path):
    cfg = project(MONTHLY_AND_YEARLY)
    table = tmp_path / "dmc" / "330019.csv"
    table.write_text("timestamp,temperatura\n2017-01-01 00:00,1\n")
    with caplog.at_level(logging.INFO):
        figures = run(build(cfg))
    assert {f.slot["site"] for f in figures} == {"Quinta Normal", "Pudahuel"}
    assert "site=Cerrillos: no data to draw; skipped" in caplog.text


def test_custom_compares_levels_and_variables(project):
    """Two layers of one source: the surface against the level above, and a second variable."""
    cfg = project(
        {
            "niveles": {
                "type": "custom",
                "when": "2018-01-01",
                "layers": [
                    {
                        "type": "series",
                        "source": "MODEL",
                        "var": "Temperatura",
                        "x": "time",
                        "label": "superficie",
                        "reduce": {"z": {"isel": 0}},
                    },
                    {
                        "type": "series",
                        "source": "MODEL",
                        "var": "Temperatura",
                        "x": "time",
                        "label": "nivel 2",
                        "reduce": {"z": {"isel": 2}},
                    },
                    {
                        "type": "series",
                        "source": "MODEL",
                        "var": "HumRel",
                        "x": "time",
                        "label": "humedad",
                    },
                ],
            }
        }
    )
    cfg.sources["MODEL"].reduce = None  # keep the levels; each layer picks its own
    (figure,) = run(build(cfg))
    surface, above, humidity = (layer.data["value"] for layer in figure.layers)
    assert surface.dims == above.dims == ("time",)
    np.testing.assert_allclose(surface.values - above.values, 2 * 6.5, atol=1e-4)
    np.testing.assert_allclose(humidity.values, 60.0)


def test_named_types_are_layers(project):
    cfg = project(
        {
            "serie": {
                "type": "timeseries",
                "compare": ["DMC", "MODEL"],
                "vars": ["Temperatura"],
            },
            "pares": {
                "type": "scatter",
                "compare": ["DMC", "MODEL"],
                "vars": ["Temperatura"],
            },
            "mapa": {
                "type": "spatial-overlay",
                "sources": ["MODEL", "DMC"],
                "vars": ["Temperatura"],
            },
        }
    )
    assert [n.kind for n in needs_of(cfg, cfg.plots["serie"], "Temperatura")] == [
        "series",
        "series",
    ]
    (pairs,) = needs_of(cfg, cfg.plots["pares"], "Temperatura")
    assert pairs.roles == {"x": ("DMC", "Temperatura"), "y": ("MODEL", "Temperatura")}
    assert [n.kind for n in needs_of(cfg, cfg.plots["mapa"], "Temperatura")] == [
        "contourf",
        "points",
    ]
    assert isinstance(cfg.plots.get("serie"), object) and not isinstance(
        cfg.plots["serie"], CustomPlot
    )


def test_describe(project):
    lines = describe(build(project(MONTHLY_AND_YEARLY)))
    assert lines[0].startswith("Plan: 2 read(s)")
    assert any(
        line.startswith("  read DMC: Temperatura; 2018-01 .. 2018-03, every station")
        for line in lines
    )
    assert any("compare DMC, MODEL: used by anual, mensual" in line for line in lines)
