"""``where:`` — which places a plot looks at."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, model_validator

from ._common import STRICT

Scalar = str | int | float


class ShapefileSelection(BaseModel):
    """Regions of a shapefile picked by the value of one of its columns."""

    model_config = STRICT

    path: Path
    field: str
    value: Scalar | list[Scalar]


class WhereConfig(BaseModel):
    """A selection: every key is a constraint, and a place must meet all of them."""

    model_config = STRICT

    sites: list[Scalar] | dict[str, Any] | None = None
    """Station ids or keys, or ``{column: value or [values]}`` on the station attributes."""
    polygon: list[tuple[float, float]] | list[list[tuple[float, float]]] | None = None
    shapefile: ShapefileSelection | None = None
    clip_to: str | None = None
    """A source whose footprint bounds the selection."""

    @model_validator(mode="after")
    def _not_empty(self) -> "WhereConfig":
        """A selection without constraints selects nothing in particular."""
        if all(
            getattr(self, key) is None
            for key in ("sites", "polygon", "shapefile", "clip_to")
        ):
            raise ValueError(
                "a where entry needs at least one of sites, polygon, shapefile, clip_to."
            )
        return self
