"""Drawing v2 figures, and a v2 file run from end to end."""

from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
import pytest

from ClimateGraph.appkernel import AppKernel
from ClimateGraph.plot.render import NOT_COSAMPLED, render
from ClimateGraph.products import build, run
from ClimateGraph.utils.plot_utils import slugify

from .conftest import STATIONS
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


def test_run_v2_writes_every_figure(project, tmp_path):
    project(MONTHLY_AND_YEARLY)
    AppKernel().run_v2(tmp_path / "config.yaml")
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


def test_cycle_ticks_sit_on_the_buckets(project, kept):
    draw(
        project(
            {
                "ciclo": {
                    "type": "timecycle",
                    "compare": ["DMC", "MODEL"],
                    "when": "2018-01 .. 2018-03",
                    "time_buckets": "month",
                    "vars": ["Temperatura"],
                }
            }
        )
    )
    (ax,) = kept[0].axes
    assert list(ax.get_xticks()) == [1, 2, 3]
    assert list(ax.lines[0].get_xdata()) == [1, 2, 3]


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
    series, field = kept
    assert (series.axes[0].get_xlabel(), series.axes[0].get_ylabel()) == ("Fecha", "T")
    assert field.axes[-1].get_ylabel() == "T del modelo"
