"""What each variable means: its display unit, how it aggregates, how it converts."""

from __future__ import annotations

import logging

import xarray as xr

from ClimateGraph.config.variables import (
    VariableEntry,
    variable_aggregate,
    variable_unit,
)
from ClimateGraph.utils.dataset_utils import apply_operation, change_unit

from .forms import UNITS

log = logging.getLogger(__name__)

__all__ = ["Catalog", "apply_operation", "to_unit"]


class Catalog:
    """The ``variables:`` block: one entry per variable a plot may draw."""

    def __init__(self, entries: dict[str, VariableEntry] | None = None):
        self.entries = dict(entries or {})

    def __contains__(self, var: str) -> bool:
        return var in self.entries

    def __iter__(self):
        return iter(self.entries)

    def unit(self, var: str) -> str | None:
        """The unit a variable is drawn in; None keeps its native unit."""
        return variable_unit(self.entries.get(var))

    def aggregate(self, var: str) -> str:
        """How a variable aggregates in time: ``mean``, ``sum``, ``min`` or ``max``."""
        return variable_aggregate(self.entries.get(var))


def to_unit(da: xr.DataArray, unit: str | None) -> xr.DataArray:
    """``da`` in ``unit``, converted from the unit it records.

    Parameters
    ----------
    da : xr.DataArray
        Data whose ``units`` attribute names its unit, if known.
    unit : str | None
        The unit wanted. None leaves the data as it is.

    Returns
    -------
    xr.DataArray
        The converted data, its ``units`` attribute updated. Unchanged, with a
        warning, when a unit is asked for but the native one is unknown.
    """
    source = da.attrs.get(UNITS)
    if unit is None or source == unit:
        return da
    if source is None:
        log.warning(
            "%s: drawn in %s was asked for, but its own unit is not declared; left as it is.",
            da.name,
            unit,
        )
        return da
    attrs = {**da.attrs, UNITS: unit}
    converted = change_unit(da, source, unit)
    converted.attrs.update(attrs)
    return converted
