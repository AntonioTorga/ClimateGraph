"""regrid: a grid onto another grid's cells."""

from __future__ import annotations

import xarray as xr

from ClimateGraph.data.forms import Grid
from ClimateGraph.utils.dataset_utils import _record
from ClimateGraph.utils.resample_engine import get_engine

from ._common import grid_cell_size, stacked


def regrid(
    source: Grid, onto: Grid, method: str | None = None, radius: float | None = None
) -> Grid:
    """``source``'s values on ``onto``'s cells.

    Fine onto coarse averages the fine cells that fall in each coarse cell
    (each fine cell goes to its nearest coarse cell). Coarse onto fine takes the
    nearest coarse cell: there is no detail to recover, only to invent.

    Parameters
    ----------
    source, onto : Grid
        The grid moved, and the grid whose cells it moves onto.
    method : str | None
        ``mean`` or ``nearest``; None picks by which grid is finer.
    radius : float | None
        Metres; None is one and a half cells of the coarser grid.
    """
    source_size, onto_size = grid_cell_size(source), grid_cell_size(onto)
    method = method or ("mean" if source_size < onto_size else "nearest")
    shape = onto.ds["latitude"].shape
    engine = get_engine()
    data = {}
    if method == "nearest":
        radius = radius if radius is not None else 1.5 * max(source_size, onto_size)
        index, _ = engine.neighbours(source.geometry, onto.geometry, radius, 1)
        for var in source.variables:
            picked = engine.gather(
                stacked(source.ds[var]), index, dims=("y", "x"), shape=shape
            )
            picked.attrs = dict(source.ds[var].attrs)
            data[var] = picked
    elif method == "mean":
        radius = radius if radius is not None else 1.5 * onto_size
        target = engine.nearest(onto.geometry, source.geometry, radius)
        for var in source.variables:
            data[var] = engine.average_into(stacked(source.ds[var]), target, shape)
    else:
        raise ValueError(f"unknown regrid method {method!r}; use mean or nearest.")
    ds = xr.Dataset(data, attrs=dict(source.ds.attrs)).assign_coords(
        latitude=onto.ds["latitude"], longitude=onto.ds["longitude"]
    )
    _record(ds, f"regridded onto {onto.name} ({method})")
    return Grid(ds, source.name)
