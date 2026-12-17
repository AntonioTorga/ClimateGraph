"""The configuration pages name every reader, plot type, layer, decoration and key."""

import re
import typing
from pathlib import Path

import pytest
from pydantic import BaseModel

import ClimateGraph  # noqa: F401
from ClimateGraph.config import environment, plots, selection, sources, variables
from ClimateGraph.plot.decorator import Decorator
from ClimateGraph.plot.primitive import Primitive
from ClimateGraph.reader.reader.reader import Reader

PAGES = Path(__file__).resolve().parents[1] / "docs" / "source" / "configuration"

# Base of the CSV layouts: it registers like its subclasses but reads no layout itself.
BASE_READERS = {"CSVPointSurfaceReader"}


def _documented() -> set[str]:
    """Every ``literal`` on the pages, whole and word by word, plus every YAML key."""
    text = "\n".join(page.read_text() for page in PAGES.glob("*.rst"))
    words: set[str] = set()
    for literal in re.findall(r"``(.+?)``", text):
        words.add(literal)
        words.update(re.findall(r"[\w-]+", literal))
    words.update(re.findall(r"^\s*([\w-]+):", text, flags=re.M))
    return words


def _keys(model: type[BaseModel]) -> list[str]:
    """The keys a file writes for a model: the input alias where there is one."""
    keys = []
    for name, info in model.model_fields.items():
        alias = (
            info.validation_alias if isinstance(info.validation_alias, str) else None
        )
        keys.append(alias or info.alias or name)
    return keys


def _members(union) -> tuple[type[BaseModel], ...]:
    """The models of an ``Annotated[Union[...], discriminator]``."""
    return typing.get_args(typing.get_args(union)[0])


def _cases() -> list:
    cases = []
    for cls in plots.PLOT_TYPES:
        for name in typing.get_args(cls.model_fields["type"].annotation):
            cases.append(pytest.param([name], id=f"plot type {name}"))
        for key in _keys(cls):
            cases.append(pytest.param([key], id=f"{cls.__name__}.{key}"))
    for registry, kind in (
        (Primitive.registry, "layer"),
        (Decorator.registry, "decoration"),
    ):
        for cls in sorted(set(registry.values()), key=lambda c: c.__name__):
            for alias in cls.aliases:
                cases.append(pytest.param([alias], id=f"{kind} {alias}"))
    models = [
        environment.EnvironmentConfig,
        environment.FigureDefaults,
        variables.VariableConfig,
        sources.SourceConfig,
        sources.VarSpec,
        sources.SitesConfig,
        sources.PointItem,
        sources.PointsTable,
        selection.WhereConfig,
        selection.ShapefileSelection,
        *_members(plots.LayerModel),
        *_members(plots.DecorationModel),
    ]
    for model in models:
        for key in _keys(model):
            cases.append(pytest.param([key], id=f"{model.__name__}.{key}"))
    readers: dict[type, list[str]] = {}
    for by_name in Reader.registry.values():
        for name, cls in by_name.items():
            readers.setdefault(cls, []).append(name)
    for cls, names in sorted(readers.items(), key=lambda item: item[0].__name__):
        if cls.__name__ in BASE_READERS:
            continue
        # A reader passes when any of the names it is registered under is written.
        cases.append(pytest.param(names, id=f"reader {cls.__name__}"))
        for key in _keys(cls.Options):
            cases.append(pytest.param([key], id=f"{cls.__name__}.Options.{key}"))
    return cases


DOCUMENTED = _documented()


@pytest.mark.parametrize("names", _cases())
def test_named_in_configuration_pages(names):
    assert any(name in DOCUMENTED for name in names), (
        f"none of {names} appears in docs/source/configuration/*.rst"
    )
