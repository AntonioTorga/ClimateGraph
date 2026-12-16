"""The planner's layers hold what v1 computed inside its plot loops.

``parity_v1.npz`` holds v1's results for these cases, computed before v1 was
removed: per figure and layer, the series v1's timeseries drew (its domain, the
period, the rest averaged, units).
"""

from pathlib import Path

import numpy as np
import pytest

from ClimateGraph.config import validate
from ClimateGraph.config.load import _resolve_paths
from ClimateGraph.config.migrate import migrate_file
from ClimateGraph.products import build, run

REPO = Path(__file__).resolve().parents[2]
V1 = np.load(Path(__file__).with_name("parity_v1.npz"))
pytestmark = pytest.mark.slow


def v2_figures(config: Path):
    data = migrate_file(config, cwd=REPO).config
    _resolve_paths(data, config.parent)
    return run(build(validate(data)))


def test_timeseries_of_the_integration_config(monkeypatch):
    monkeypatch.chdir(REPO)
    config = REPO / "test_data" / "configs" / "test-definition.yaml"
    figures = [f for f in v2_figures(config) if f.plot == "ts"]
    assert len(figures) == int(V1["ts|count"])
    for figure in figures:
        for layer in figure.layers:
            key = f"ts|{figure.slot['var']}|{figure.slot['where']}|{layer.need.label}"
            np.testing.assert_allclose(layer.data["value"].values, V1[key], rtol=1e-5)


def test_custom_of_the_docs(monkeypatch):
    monkeypatch.chdir(REPO)
    config = REPO / "test_data" / "configs" / "examples-v1" / "custom.yaml"
    (figure,) = v2_figures(config)
    for layer in figure.layers:
        source = layer.need.roles["value"][0]
        np.testing.assert_allclose(
            layer.data["value"].values, V1[f"custom|{source}"], rtol=1e-5
        )
