"""bin_rows: rows onto a grid's cells, per time bin."""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.data.forms import Grid, Obs
from ClimateGraph.utils.dataset_utils import _record
from ClimateGraph.utils.resample_engine import get_engine

from ._common import grid_cell_size


def _period_alias(freq: str) -> str:
    """The period alias of a resample frequency: ``MS`` and ``ME`` are both ``M``."""
    return (
        freq[:-1]
        if len(freq) > 1
        and freq[-1] in "SE"
        and freq[:-1].isalpha()
        and freq.upper() == freq
        else freq
    )


def bin_rows(
    rows: Obs, grid: Grid, freq: str = "D", radius: float | None = None
) -> Grid:
    """The mean of the rows that fall in each cell, per time bin.

    Each row goes to its nearest cell; a row farther than ``radius`` from every
    cell is left out. The number of rows behind each value is kept as the
    ``{var}_count`` coordinate.

    Parameters
    ----------
    rows : Obs
        The rows.
    grid : Grid
        The cells.
    freq : str
        The time bins, as a pandas frequency (``D``, ``h``, ``MS``...).
    radius : float | None
        Metres; None is one cell.
    """
    radius = radius if radius is not None else grid_cell_size(grid)
    shape = grid.ds["latitude"].shape
    n_cells = int(np.prod(shape))
    cell = get_engine().nearest(grid.geometry, rows.geometry, radius)
    bins = (
        pd.Series(rows.ds["time"].values)
        .dt.to_period(_period_alias(freq))
        .dt.start_time.to_numpy()
    )
    times = np.unique(bins)
    data = {}
    for var in rows.variables:
        frame = pd.DataFrame({"bin": bins, "cell": cell, "value": rows.ds[var].values})
        frame = frame[(frame["cell"] >= 0) & frame["value"].notna()]
        grouped = frame.groupby(["bin", "cell"])["value"].agg(["mean", "count"])
        mean = np.full((len(times), n_cells), np.nan)
        count = np.zeros((len(times), n_cells), dtype=int)
        t = np.searchsorted(times, grouped.index.get_level_values("bin"))
        c = grouped.index.get_level_values("cell").to_numpy()
        mean[t, c] = grouped["mean"].to_numpy()
        count[t, c] = grouped["count"].to_numpy()
        data[var] = xr.DataArray(
            mean.reshape((len(times), *shape)),
            dims=("time", "y", "x"),
            attrs=dict(rows.ds[var].attrs),
        ).assign_coords(
            {f"{var}_count": (("time", "y", "x"), count.reshape((len(times), *shape)))}
        )
    ds = xr.Dataset(data, attrs=dict(rows.ds.attrs)).assign_coords(
        time=times, latitude=grid.ds["latitude"], longitude=grid.ds["longitude"]
    )
    _record(ds, f"binned {rows.name}'s rows onto {grid.name} per {freq}")
    return Grid(ds, rows.name)
