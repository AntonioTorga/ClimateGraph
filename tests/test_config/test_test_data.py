"""The control files in ``test_data/configs``: each validates, and each runs over the samples."""

from pathlib import Path

import pytest

from ClimateGraph.appkernel import AppKernel
from ClimateGraph.config import load_config

CONFIGS = sorted(
    (Path(__file__).resolve().parents[2] / "test_data" / "configs").glob("*.yaml")
)


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.name)
def test_validates(path):
    load_config(path)


@pytest.mark.slow
@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.name)
def test_runs(path, tmp_path):
    out = tmp_path / "out"
    child = tmp_path / "config.yaml"
    child.write_text(
        f"extends: {path}\nenvironment: {{output: {out}, cache: {tmp_path / 'cache'}}}\n"
    )
    AppKernel().run(child)
    assert [*out.rglob("*.png"), *out.rglob("*.jpg")]
