"""The planner's layers hold what v1 computed inside its plot loops."""

import logging
from pathlib import Path

import numpy as np
import pytest

from ClimateGraph.config import validate
from ClimateGraph.config.load import _resolve_paths
from ClimateGraph.config.migrate import migrate_file
from ClimateGraph.products import build, run
from ClimateGraph.utils.dataset_utils import change_unit, time_resampling
from ClimateGraph.utils.parser import Parser

REPO = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.slow


def v2_figures(config: Path):
    data = migrate_file(config, cwd=REPO).config
    _resolve_paths(data, config.parent)
    return run(build(validate(data)))


def v1_series(data, domain, var, timestep, when, unit):
    """What v1's timeseries draws for one dataset: domain, time, the rest averaged, units."""
    d = domain.apply(data) if domain is not None else data
    da = time_resampling(d.obj, timestep=timestep, time_interval=when)[var]
    da = da.reduce(np.nanmean, [dim for dim in da.dims if dim != "time"])
    return change_unit(da, d.var_unit(var), unit)


def test_timeseries_of_the_integration_config(monkeypatch):
    monkeypatch.chdir(REPO)
    config = REPO / "test_data" / "configs" / "test-definition.yaml"
    logging.disable(logging.WARNING)
    try:
        _, data, plots, domains = Parser.parse_control(config)
    finally:
        logging.disable(logging.NOTSET)
    figures = [f for f in v2_figures(config) if f.plot == "ts"]
    assert len(figures) == plots["ts"].expected_figures()
    units = {"Temperatura": "kelvin", "Presion": "pascal"}
    for figure in figures:
        for layer in figure.layers:
            expected = v1_series(
                data[layer.need.label],
                domains[figure.slot["where"]],
                figure.slot["var"],
                "D",
                "1/1/2019-1/2/2019",
                units[figure.slot["var"]],
            )
            np.testing.assert_allclose(
                layer.data["value"].values, expected.values, rtol=1e-5
            )


def test_custom_of_the_docs(monkeypatch):
    monkeypatch.chdir(REPO)
    config = REPO / "docs" / "examples" / "configs" / "custom.yaml"
    _, data, _, _ = Parser.parse_control(config)
    (figure,) = v2_figures(config)
    for layer in figure.layers:
        source = layer.need.roles["value"][0]
        expected = v1_series(
            data[source], None, "PM25", None, "1/6/2021 - 7/6/2021", "ug/m**3"
        )
        np.testing.assert_allclose(
            layer.data["value"].values, expected.values, rtol=1e-5
        )
