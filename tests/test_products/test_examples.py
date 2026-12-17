"""Every documentation example runs and writes at least one figure.

The examples are copied to a tmp dir first: they write to ``../output``,
relative to their own folder.
"""

import shutil
from pathlib import Path

import pytest

from ClimateGraph.appkernel import AppKernel

EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "examples"
CONFIGS = sorted((EXAMPLES / "configs").glob("*.yaml"))
pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def examples(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("examples")
    shutil.copytree(EXAMPLES / "configs", root / "configs")
    shutil.copytree(EXAMPLES / "data", root / "data")
    return root


@pytest.mark.parametrize("config", CONFIGS, ids=[c.stem for c in CONFIGS])
def test_example_writes_a_figure(examples, config):
    AppKernel().run(examples / "configs" / config.name)
    figures = [
        p
        for p in (examples / "output" / config.stem).rglob("*")
        if p.suffix in (".png", ".jpg") and "cache" not in p.parts
    ]
    assert figures, f"{config.name} wrote no figure"
