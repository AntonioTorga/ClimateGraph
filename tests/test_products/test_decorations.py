"""Decorations drawn over a custom plot's layers, from a v2 file to the figure."""

import pytest

from ClimateGraph.config import ConfigError
from ClimateGraph.plot.decorators import HLine
from ClimateGraph.plot.render import render
from ClimateGraph.products import build, run
from ClimateGraph.utils.general_utils import ReferenceEnum


def custom(decorations, **extra):
    return {
        "combo": {
            "type": "custom",
            "vars": ["Temperatura"],
            "when": "2018-01",
            "layers": [{"type": "series", "source": "DMC", "x": "time"}],
            "decorations": decorations,
            **extra,
        }
    }


def draw(cfg) -> list:
    return [render(figure, cfg) for figure in run(build(cfg))]


@pytest.fixture
def spied(monkeypatch):
    """The decoration configs HLine draws, in order."""
    drawn = []
    original = HLine.draw

    def spy(self, ax, data):
        drawn.append(self.decoration_config)
        return original(self, ax, data)

    monkeypatch.setattr(HLine, "draw", spy)
    return drawn


def test_literal_and_derived_lines_render(project):
    cfg = project(
        custom(
            [
                {
                    "type": "hline",
                    "at": 50,
                    "label": "Norma",
                    "style": {"color": "red"},
                },
                {"type": "hline", "source": "DMC", "at": "p95", "label": "P95"},
            ]
        )
    )
    assert len(draw(cfg)) == 1


def test_vline_at_argmax_renders(project):
    # argmax needs a series, so the stations are averaged away first.
    cfg = project(
        custom(
            [
                {
                    "type": "vline",
                    "source": "DMC",
                    "x": "time",
                    "at": "argmax",
                    "reduce": {"site": "mean"},
                }
            ]
        )
    )
    assert len(draw(cfg)) == 1


def test_argmax_over_extra_dims_says_how_to_fix_it(project):
    cfg = project(
        custom([{"type": "vline", "source": "DMC", "x": "time", "at": "argmax"}])
    )
    with pytest.raises(ValueError, match="reduce"):
        draw(cfg)


def test_decorations_draw_after_every_primitive(project, monkeypatch):
    from ClimateGraph.plot.primitives import Series

    order = []
    render_series, draw_line = Series.render, HLine.draw

    def spy_render(self, *a, **kw):
        order.append("primitive")
        return render_series(self, *a, **kw)

    def spy_draw(self, *a, **kw):
        order.append("decoration")
        return draw_line(self, *a, **kw)

    monkeypatch.setattr(Series, "render", spy_render)
    monkeypatch.setattr(HLine, "draw", spy_draw)
    draw(project(custom([{"type": "hline", "at": 50}])))
    assert order == ["primitive", "decoration"]


def test_expanded_positions_each_draw(project, spied):
    draw(
        project(custom([{"type": "hline", "source": "DMC", "at": [0, "mean", "max"]}]))
    )
    assert [c.at for c in spied] == [0.0, ReferenceEnum.mean, ReferenceEnum.max]


def test_label_template_names_each_expansion(project, spied):
    draw(
        project(
            custom(
                [
                    {
                        "type": "hline",
                        "source": "DMC",
                        "at": ["mean", "p95"],
                        "label": "Obs {at}",
                    }
                ]
            )
        )
    )
    assert [c.label for c in spied] == ["Obs mean", "Obs p95"]


def test_plain_label_survives_expansion(project, spied):
    draw(project(custom([{"type": "hline", "at": 50, "label": "Norma diaria"}])))
    assert [c.label for c in spied] == ["Norma diaria"]


def test_a_source_without_a_var_needs_the_plot_vars(project):
    plots = custom([{"type": "hline", "source": "DMC", "at": "mean"}])
    plots["combo"].pop("vars")
    plots["combo"]["layers"][0]["var"] = "Temperatura"
    with pytest.raises(ConfigError, match="set no var"):
        project(plots)


def test_a_literal_decoration_needs_nothing(project):
    plots = custom([{"type": "hline", "at": 50}])
    plots["combo"].pop("vars")
    plots["combo"]["layers"][0]["var"] = "Temperatura"
    cfg = project(plots)
    assert len(cfg.plots["combo"].decorations) == 1


def test_a_layer_period_is_spelt_when(project):
    plots = custom([])
    plots["combo"]["layers"][0]["time"] = "2018-02"
    with pytest.raises(ConfigError, match="time"):
        project(plots)
    plots["combo"]["layers"][0]["when"] = plots["combo"]["layers"][0].pop("time")
    assert project(plots).plots["combo"].layers[0].when == "2018-02"
