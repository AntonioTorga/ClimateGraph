"""``variables:`` — what each plotted variable means."""

from typing import Literal

from pydantic import BaseModel

from ._common import STRICT, Unit

Aggregate = Literal["mean", "sum", "min", "max"]


class VariableConfig(BaseModel):
    """A variable's display unit and how it aggregates in time."""

    model_config = STRICT

    unit: Unit | None = None
    aggregate: Aggregate = "mean"


# `Temperatura: degC` is the unit alone; an empty entry keeps the native unit.
VariableEntry = Unit | VariableConfig | None


def variable_unit(entry: VariableEntry) -> str | None:
    """The display unit an entry names, or None."""
    if isinstance(entry, VariableConfig):
        return entry.unit
    return entry


def variable_aggregate(entry: VariableEntry) -> str:
    """How an entry aggregates in time."""
    if isinstance(entry, VariableConfig):
        return entry.aggregate
    return "mean"
