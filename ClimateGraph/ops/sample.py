"""sample_at: one form's values at another's places (and times).

Dense is sampled at sparse: a grid at stations or rows, stations at rows,
never the other way. Each case is its own implementation behind one name.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.data.forms import Form, Grid, Obs, Points
from ClimateGraph.utils.dataset_utils import _record

from ._common import (
    collapse,
    coords_on,
    drop_cell_coords,
    grid_cell_size,
    stacked,
    time_step,
)
from .neighbours import neighbours

# Neighbours a gaussian sample weighs.
GAUSSIAN_NEIGHBOURS = 8


def sample_at(
    source: Form,
    support: Form,
    radius: float | None = None,
    method: str = "nearest",
    sigma: float | None = None,
    dt: pd.Timedelta | None = None,
    aggregate: dict[str, str] | None = None,
) -> Form:
    """``source``'s values at ``support``'s places, in the form of ``support``.

    Parameters
    ----------
    source : Form
        The dense side: a grid, or stations sampled at rows or paired to other
        stations.
    support : Form
        The places (and, for rows, the times) to sample at.
    radius : float | None
        Metres a place may be from the nearest source place. None, for a grid,
        is one and a half cells; stations need it given.
    method : str
        ``nearest``, or ``gaussian`` (grid sources only).
    sigma : float | None
        Metres, for ``gaussian``; None is one cell.
    dt : pd.Timedelta | None
        For rows: how far a source time may be from a row's time. None is half
        the source's time step.
    aggregate : dict[str, str] | None
        Per variable, how values over a row's period collapse; ``mean`` when
        not given.

    Returns
    -------
    Form
        ``Points`` or ``Obs``, with the support's places and ``source``'s
        variables, units and name.

    Raises
    ------
    ValueError
        For a direction that samples sparse at dense, or stations without a
        radius, or an accumulated variable on rows without periods.
    """
    kinds = (source.kind, support.kind)
    if kinds == ("grid", "points"):
        out = _grid_at_places(source, support, "site", radius, method, sigma)
    elif kinds == ("grid", "obs"):
        out = _grid_at_rows(source, support, radius, method, sigma, dt, aggregate or {})
    elif kinds == ("points", "obs"):
        out = _stations_at_rows(source, support, radius, dt, aggregate or {})
    elif kinds == ("points", "points"):
        out = _stations_at_stations(source, support, radius)
    elif kinds == ("grid", "grid"):
        raise ValueError("a grid goes onto another grid with regrid, not sample_at.")
    else:
        raise ValueError(
            f"{source.name} ({source.kind}) is not sampled at {support.name} ({support.kind}): "
            "dense is sampled at sparse, never the other way. Rows onto a grid is bin."
        )
    return out


def _grid_radius(grid: Grid, radius: float | None) -> float:
    return radius if radius is not None else 1.5 * grid_cell_size(grid)


def _weights(index, distance, method, sigma, grid):
    if method == "nearest":
        return None
    if method != "gaussian":
        raise ValueError(
            f"unknown sampling method {method!r}; use nearest or gaussian."
        )
    sigma = sigma if sigma is not None else grid_cell_size(grid)
    return np.where(index >= 0, np.exp(-(distance**2) / (2 * sigma**2)), 0.0)


def _pick(field: xr.DataArray, index, weights, dim: str, **time_index) -> xr.DataArray:
    """Values of a stacked grid field at the neighbour indices, one per place along ``dim``."""
    if weights is None:
        picked = field.isel(
            cell=xr.DataArray(np.maximum(index[:, 0], 0), dims=dim), **time_index
        )
        return picked.where(xr.DataArray(index[:, 0] >= 0, dims=dim))
    near = field.isel(
        cell=xr.DataArray(np.maximum(index, 0), dims=(dim, "near")), **time_index
    )
    w = xr.DataArray(weights, dims=(dim, "near")).where(near.notnull(), 0.0)
    total = w.sum("near")
    return ((near.fillna(0.0) * w).sum("near") / total).where(total > 0)


def _grid_at_places(
    grid: Grid, points: Points, dim: str, radius, method, sigma
) -> Points:
    radius = _grid_radius(grid, radius)
    k = 1 if method == "nearest" else GAUSSIAN_NEIGHBOURS
    index, distance = neighbours(
        grid.geometry, points.geometry, radius, k, capped=k > 1
    )
    weights = _weights(index, distance, method, sigma, grid)
    data = {}
    for var in grid.variables:
        picked = drop_cell_coords(_pick(stacked(grid.ds[var]), index, weights, dim))
        picked.attrs = dict(grid.ds[var].attrs)
        data[var] = picked
    ds = xr.Dataset(data, attrs=dict(grid.ds.attrs)).assign_coords(
        coords_on(points.ds, {dim})
    )
    _record(
        ds,
        f"sampled at {points.name}'s {points.ds.sizes[dim]} places ({method}, radius {radius:.0f} m)",
    )
    return Points(ds, grid.name)


def _nearest_times(times, row_times, dt):
    """Index of each row's nearest source time, and whether it is within ``dt``.

    A row exactly halfway between two times takes the earlier one.
    """
    times = np.asarray(times)
    if len(times) == 1:
        position = np.zeros(len(row_times), dtype=int)
    else:
        right = np.clip(np.searchsorted(times, row_times), 1, len(times) - 1)
        left = right - 1
        nearer_left = np.abs(row_times - times[left]) <= np.abs(
            times[right] - row_times
        )
        position = np.where(nearer_left, left, right)
    close = np.abs(times[position] - row_times) <= pd.Timedelta(dt).to_timedelta64()
    return position, close


def _grid_at_rows(grid: Grid, rows: Obs, radius, method, sigma, dt, aggregate) -> Obs:
    radius = _grid_radius(grid, radius)
    k = 1 if method == "nearest" else GAUSSIAN_NEIGHBOURS
    index, distance = neighbours(grid.geometry, rows.geometry, radius, k, capped=k > 1)
    weights = _weights(index, distance, method, sigma, grid)
    row_coords = coords_on(rows.ds, {"obs", "bnds"})
    data = {}
    timed = "time" in grid.ds.dims
    times = grid.ds["time"].values if timed else None
    for var in grid.variables:
        field = stacked(grid.ds[var])
        if not timed:
            picked = _pick(field, index, weights, "obs")
        elif rows.periods is None:
            step = dt if dt is not None else (time_step(times) or pd.Timedelta(0)) / 2
            position, close = _nearest_times(times, rows.ds["time"].values, step)
            picked = _pick(
                field, index, weights, "obs", time=xr.DataArray(position, dims="obs")
            )
            picked = picked.where(xr.DataArray(close, dims="obs"))
        else:
            picked = _over_periods(
                field, index, weights, times, rows, aggregate.get(var, "mean")
            )
        picked = drop_cell_coords(picked).drop_vars("time", errors="ignore")
        picked.attrs = dict(grid.ds[var].attrs)
        data[var] = picked
    ds = xr.Dataset(data, attrs=dict(grid.ds.attrs)).assign_coords(row_coords)
    _record(
        ds,
        f"sampled at {rows.name}'s {rows.ds.sizes['obs']} rows ({method}, radius {radius:.0f} m)",
    )
    return Obs(ds, grid.name)


def _over_periods(field, index, weights, times, rows, method) -> xr.DataArray:
    """Each row's value: the grid at its place, collapsed over the row's own period."""
    starts, ends = rows.periods
    at_place = drop_cell_coords(_pick(field, index, weights, "obs")).transpose(
        "obs", "time", ...
    )
    values = np.asarray(at_place.values)
    out = np.full((values.shape[0], *values.shape[2:]), np.nan)
    for i in range(values.shape[0]):
        inside = (times >= starts[i]) & (times < ends[i])
        if inside.any():
            out[i] = collapse(values[i, inside], method, axis=0)
    dims = ("obs", *at_place.dims[2:])
    return xr.DataArray(out, dims=dims)


def _stations_at_rows(stations: Points, rows: Obs, radius, dt, aggregate) -> Obs:
    if radius is None:
        raise ValueError(
            f"say how far a station of {stations.name} may be from a row of {rows.name}: match.radius."
        )
    periods = rows.periods
    accumulated = [v for v in stations.variables if aggregate.get(v, "mean") == "sum"]
    if periods is None and accumulated:
        raise ValueError(
            f"{accumulated} accumulate, so each row of {rows.name} needs the period it covers "
            "(start_col/end_col); over a ±dt window the total would depend on dt."
        )
    k = min(stations.ds.sizes["site"], 16)
    index, _ = neighbours(stations.geometry, rows.geometry, radius, k)
    ordered = stations.ds.sortby("time")
    times = ordered["time"].values
    row_times = rows.ds["time"].values
    step = dt if dt is not None else (time_step(times) or pd.Timedelta(0)) / 2
    data = {}
    for var in stations.variables:
        method = aggregate.get(var, "mean")
        values = np.asarray(ordered[var].transpose("time", "site").values, dtype=float)
        out = np.full(rows.ds.sizes["obs"], np.nan)
        for i in range(len(out)):
            near = index[i][index[i] >= 0]
            if near.size == 0:
                continue
            if periods is None:
                window = pd.Timedelta(step).to_timedelta64()
                lo = np.searchsorted(times, row_times[i] - window, "left")
                hi = np.searchsorted(times, row_times[i] + window, "right")
            else:
                # A station value is taken to cover the interval it is stamped at
                # the start of: [start, end) of the row.
                lo = np.searchsorted(times, periods[0][i], "left")
                hi = np.searchsorted(times, periods[1][i], "left")
            if hi <= lo:
                continue
            per_station = collapse(values[lo:hi][:, near], method, axis=0)
            out[i] = collapse(per_station, "mean", axis=0)
        data[var] = xr.DataArray(out, dims="obs", attrs=dict(stations.ds[var].attrs))
    ds = xr.Dataset(data, attrs=dict(stations.ds.attrs)).assign_coords(
        coords_on(rows.ds, {"obs", "bnds"})
    )
    how = "over each row's period" if periods is not None else f"within ±{step}"
    _record(
        ds,
        f"stations within {radius:.0f} m of each of {rows.name}'s rows, {how}, averaged",
    )
    return Obs(ds, stations.name)


def _stations_at_stations(source: Points, support: Points, radius) -> Points:
    if radius is None:
        raise ValueError(
            f"say how far a station of {source.name} may be from one of {support.name}: match.radius."
        )
    index, _ = neighbours(source.geometry, support.geometry, radius, 1)
    data = {}
    for var in source.variables:
        picked = source.ds[var].isel(
            site=xr.DataArray(np.maximum(index[:, 0], 0), dims="site")
        )
        picked = picked.where(xr.DataArray(index[:, 0] >= 0, dims="site"))
        picked = picked.drop_vars(
            [c for c in picked.coords if "site" in picked[c].dims], errors="ignore"
        )
        picked.attrs = dict(source.ds[var].attrs)
        data[var] = picked
    ds = xr.Dataset(data, attrs=dict(source.ds.attrs)).assign_coords(
        coords_on(support.ds, {"site"})
    )
    _record(ds, f"paired to {support.name}'s stations within {radius:.0f} m")
    return Points(ds, source.name)
