"""Drawing v2 figures, and a v2 file run from end to end."""

from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import yaml

from ClimateGraph.appkernel import AppKernel
from ClimateGraph.config import load_config
from ClimateGraph.plot.render import NOT_COSAMPLED, render
from ClimateGraph.products import build, run
from ClimateGraph.utils.plot_utils import slugify

from .conftest import STATIONS, field
from .test_planner import MONTHLY_AND_YEARLY


@pytest.fixture
def kept(monkeypatch):
    """The figures render draws, left open to inspect."""
    figures = []
    pyplot = SimpleNamespace(figure=plt.figure, close=figures.append)
    monkeypatch.setattr("ClimateGraph.plot.render.plt", pyplot)
    yield figures
    for fig in figures:
        plt.close(fig)


def draw(cfg) -> list:
    return [render(figure, cfg) for figure in run(build(cfg))]


def test_run_writes_every_figure(project, tmp_path):
    project(MONTHLY_AND_YEARLY)
    AppKernel().run(tmp_path / "config.yaml")
    written = sorted((tmp_path / "out").rglob("*.jpg"))
    assert {p.parent.name for p in written} == {"mensual", "anual"}
    for name, _, _ in STATIONS.values():
        assert sum(slugify(name) in p.name for p in written) == 2


def test_a_fan_out_never_repeats_a_title(project, kept):
    cfg = project(MONTHLY_AND_YEARLY)
    for figure in run(build(cfg)):
        if figure.plot == "mensual":
            render(figure, cfg)
    titles = [fig._suptitle.get_text() for fig in kept]
    assert len(titles) == len(STATIONS) == len(set(titles))
    assert "Timeseries comparison of Temperatura — Quinta Normal" in titles


def test_own_support_keeps_each_source_on_its_places(project, kept):
    cfg = project(
        {
            "libre": {
                "type": "timeseries",
                "compare": ["DMC", "MODEL"],
                "when": "2018-01",
                "timestep": "day",
                "vars": ["Temperatura"],
                "match": {"support": "own"},
            }
        }
    )
    plan = build(cfg)
    assert plan.graph.of("compare") == []
    (figure,) = run(plan)
    station, model = (layer.data["value"] for layer in figure.layers)
    # The stations average north-west of the grid's centre, where the field is colder.
    np.testing.assert_allclose(model.values - station.values, 0.53, atol=0.02)
    render(figure, cfg)
    (fig,) = kept
    assert NOT_COSAMPLED in [text.get_text() for text in fig.texts]


@pytest.mark.parametrize(
    ("bucket", "when", "ticks"),
    [
        ("month", "2018-01 .. 2018-03", [1, 2, 3]),
        ("week", "2018-01-01 .. 2018-01-21", [1, 2, 3]),
    ],
)
def test_cycle_ticks_sit_on_the_buckets(project, kept, bucket, when, ticks):
    draw(
        project(
            {
                "ciclo": {
                    "type": "timecycle",
                    "compare": ["DMC", "MODEL"],
                    "when": when,
                    "time_buckets": bucket,
                    "vars": ["Temperatura"],
                }
            }
        )
    )
    (ax,) = kept[0].axes
    assert list(ax.get_xticks()) == ticks
    assert list(ax.lines[0].get_xdata()) == ticks


def test_labels_come_from_the_plot(project, kept):
    draw(
        project(
            {
                "serie": {
                    "type": "timeseries",
                    "compare": ["DMC", "MODEL"],
                    "when": "2018-01",
                    "vars": ["Temperatura"],
                    "xlabel": "Fecha",
                    "ylabel": "T",
                },
                "mapa": {
                    "type": "spatial-map",
                    "source": "MODEL",
                    "when": "2018-01-01",
                    "vars": ["Temperatura"],
                    "colorbar_label": "T del modelo",
                },
            }
        )
    )
    series, mapa = kept
    assert (series.axes[0].get_xlabel(), series.axes[0].get_ylabel()) == ("Fecha", "T")
    assert mapa.axes[-1].get_ylabel() == "T del modelo"


SINCA = {1: ("Pudahuel", -33.39, -70.79), 2: ("Las Condes", -33.40, -70.55)}
ONE_MONTH = {
    "type": "timeseries",
    "per": ["site"],
    "when": "2018-01",
    "timestep": "day",
    "vars": ["Temperatura"],
}


def with_more_sources(project, tmp_path, plots: dict):
    """The project plus a second network, SINCA, and the model's second level, ALTO."""
    project(MONTHLY_AND_YEARLY)
    (tmp_path / "sinca").mkdir()
    pd.DataFrame(
        {
            "station": list(SINCA),
            "nombre": [v[0] for v in SINCA.values()],
            "latitud": [v[1] for v in SINCA.values()],
            "longitud": [v[2] for v in SINCA.values()],
        }
    ).to_csv(tmp_path / "sinca" / "stations.csv", index=False)
    time = pd.date_range("2018-01-01", "2018-03-31 23:00", freq="h")
    for code, (_, lat, lon) in SINCA.items():
        # One degree warmer than the field, so its line is told from DMC's.
        values = field(time, np.full(len(time), lat), np.full(len(time), lon)) + 1
        pd.DataFrame({"timestamp": time, "temperatura": values}).to_csv(
            tmp_path / "sinca" / f"{code}.csv", index=False
        )
    path = tmp_path / "config.yaml"
    config = yaml.safe_load(path.read_text())
    config["sources"]["SINCA"] = {
        "reader": "station-per-file",
        "path": "sinca/{site}.csv",
        "sites": {"table": "sinca/stations.csv", "key": "station", "id": "nombre"},
        "vars": {"Temperatura": "temperatura [degC]"},
    }
    config["sources"]["ALTO"] = {
        "reader": "defaultgrid",
        "path": "model/model_{year}.nc",
        "reduce": {"z": {"isel": 1}},
        "vars": {"Temperatura": "t [K]"},
    }
    config["plots"] = plots
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    return load_config(path)


def test_several_models_against_one_network(project, tmp_path, kept):
    cfg = with_more_sources(
        project,
        tmp_path,
        {"modelos": {**ONE_MONTH, "compare": ["DMC", "MODEL", "ALTO"]}},
    )
    figures = run(build(cfg))
    assert len(figures) == len(STATIONS)
    for figure in figures:
        assert [layer.need.label for layer in figure.layers] == ["DMC", "MODEL", "ALTO"]
        _, surface, above = (layer.data["value"] for layer in figure.layers)
        # Both grids are sampled at the station: the level above is 6.5 degC colder.
        np.testing.assert_allclose(surface - above, 6.5, atol=1e-3)
        render(figure, cfg)
    legend = kept[0].axes[0].get_legend()
    assert [t.get_text() for t in legend.get_texts()] == ["DMC", "MODEL", "ALTO"]


def test_two_networks_open_a_figure_per_network_and_station(project, tmp_path, kept):
    cfg = with_more_sources(
        project,
        tmp_path,
        {"redes": {**ONE_MONTH, "compare": ["DMC", "SINCA", "MODEL"]}},
    )
    figures = run(build(cfg))
    assert sorted((f.slot["network"], f.slot["site"]) for f in figures) == [
        ("DMC", "Cerrillos"),
        ("DMC", "Pudahuel (DMC)"),
        ("DMC", "Quinta Normal"),
        ("SINCA", "Las Condes"),
        ("SINCA", "Pudahuel (SINCA)"),
    ]
    las_condes = next(f for f in figures if f.slot["site"] == "Las Condes")
    # Only the network that owns the station draws, with the model sampled there.
    assert [layer.need.label for layer in las_condes.layers] == ["SINCA", "MODEL"]
    station, model = (layer.data["value"] for layer in las_condes.layers)
    np.testing.assert_allclose(station - model, 1, atol=0.4)
    render(las_condes, cfg)
    assert kept[0]._suptitle.get_text().endswith("— Las Condes")
