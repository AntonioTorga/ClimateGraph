"""``environment:`` — where and how a run goes."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from ._common import STRICT


class FigureDefaults(BaseModel):
    """How figures are written unless a plot's ``style`` says otherwise."""

    model_config = STRICT

    format: str = "jpg"
    dpi: int = Field(default=400, ge=1)


class EnvironmentConfig(BaseModel):
    """Output location, logging, parallelism and figure defaults."""

    model_config = STRICT

    output: Path
    log: Literal["quiet", "info", "verbose", "debug"] = "info"
    workers: int | None = Field(default=None, ge=1)
    cache: Path | None = None
    figure: FigureDefaults = Field(default_factory=FigureDefaults)
