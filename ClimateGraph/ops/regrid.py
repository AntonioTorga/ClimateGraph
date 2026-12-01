"""regrid: a grid onto another grid's cells."""

from __future__ import annotations

import numpy as np
import xarray as xr

from ClimateGraph.data.forms import Grid
from ClimateGraph.utils.dataset_utils import _record

from ._common import drop_cell_coords, grid_cell_size, stacked
from .neighbours import neighbours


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
    data = {}
    if method == "nearest":
        radius = radius if radius is not None else 1.5 * max(source_size, onto_size)
        index, _ = neighbours(source.geometry, onto.geometry, radius, 1)
        cells = xr.DataArray(np.maximum(index[:, 0], 0).reshape(shape), dims=("y", "x"))
        found = xr.DataArray((index[:, 0] >= 0).reshape(shape), dims=("y", "x"))
        for var in source.variables:
            picked = drop_cell_coords(stacked(source.ds[var]).isel(cell=cells)).where(
                found
            )
            picked.attrs = dict(source.ds[var].attrs)
            data[var] = picked
    elif method == "mean":
        radius = radius if radius is not None else 1.5 * onto_size
        target = neighbours(onto.geometry, source.geometry, radius, 1)[0][:, 0]
        n_cells = int(np.prod(shape))
        for var in source.variables:
            field = drop_cell_coords(stacked(source.ds[var])).assign_coords(
                target=("cell", target)
            )
            field = field.isel(cell=np.flatnonzero(target >= 0))
            means = field.groupby("target").mean().reindex(target=np.arange(n_cells))
            lead = [d for d in means.dims if d != "target"]
            values = means.transpose(*lead, "target").data.reshape(
                (*means.shape[:-1], *shape)
            )
            data[var] = xr.DataArray(
                values, dims=(*lead, "y", "x"), attrs=dict(source.ds[var].attrs)
            )
            if "time" in lead:
                data[var] = data[var].assign_coords(time=means["time"])
    else:
        raise ValueError(f"unknown regrid method {method!r}; use mean or nearest.")
    ds = xr.Dataset(data, attrs=dict(source.ds.attrs)).assign_coords(
        latitude=onto.ds["latitude"], longitude=onto.ds["longitude"]
    )
    _record(ds, f"regridded onto {onto.name} ({method})")
    return Grid(ds, source.name)
