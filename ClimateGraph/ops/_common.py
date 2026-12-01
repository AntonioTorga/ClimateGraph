"""Small helpers the operators share."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.data.forms import Grid
from ClimateGraph.utils.general_utils import nansum_or_nan

from .neighbours import cell_size

# How a window of values collapses, for the methods a variable can aggregate with.
COLLAPSE = {
    "mean": np.nanmean,
    "sum": nansum_or_nan,
    "min": np.nanmin,
    "max": np.nanmax,
}


def collapse(values: np.ndarray, method: str, axis: int = 0) -> np.ndarray:
    """``values`` collapsed along ``axis`` with ``method``, NaN where nothing is valid."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return COLLAPSE[method](values, axis=axis)


def grid_cell_size(grid: Grid) -> float:
    """Metres between neighbouring cells of a grid."""
    return cell_size(
        np.asarray(grid.ds["latitude"].values), np.asarray(grid.ds["longitude"].values)
    )


def time_step(times: np.ndarray) -> pd.Timedelta | None:
    """The typical gap between consecutive times; None with fewer than two."""
    times = np.sort(np.asarray(times))
    if times.size < 2:
        return None
    return pd.Timedelta(np.median(np.diff(times)))


def stacked(da: xr.DataArray) -> xr.DataArray:
    """A grid variable with its cells on one ``cell`` dimension, in C order."""
    return da.drop_vars(["latitude", "longitude"], errors="ignore").stack(
        cell=("y", "x")
    )


def drop_cell_coords(da: xr.DataArray) -> xr.DataArray:
    return da.drop_vars([c for c in ("cell", "y", "x") if c in da.coords])


def coords_on(ds: xr.Dataset, dims: set[str]) -> dict:
    """The coordinates of ``ds`` that live on ``dims`` only."""
    return {c: ds[c] for c in ds.coords if ds[c].dims and set(ds[c].dims) <= dims}
