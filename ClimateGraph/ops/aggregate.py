"""aggregate_time: time steps into longer intervals, keeping sum and count."""

from __future__ import annotations

import xarray as xr

from ClimateGraph.data.forms import Form, Obs
from ClimateGraph.utils.dataset_utils import _record


def aggregate_time(form: Form, timestep, methods: dict[str, str] | None = None) -> Form:
    """Each variable over intervals of ``timestep``, with its own method.

    The number of valid values behind each result is kept as the
    ``{var}_count`` coordinate, so a month with half its hours missing is never
    mistaken for a full one, and means of means can be recombined correctly.
    The method is recorded in the variable's ``cell_methods``.

    Parameters
    ----------
    form : Form
        Data with a time dimension; rows have to be binned first.
    timestep
        A pandas frequency, or a ``Timestep`` (which carries one).
    methods : dict[str, str] | None
        Per variable: ``mean``, ``sum``, ``min`` or ``max``; ``mean`` when not given.

    Raises
    ------
    ValueError
        For rows, which have no fixed place to aggregate at.
    """
    if isinstance(form, Obs):
        raise ValueError(
            f"{form.name}: rows have no fixed place; bin them onto a grid before aggregating in time."
        )
    freq = getattr(timestep, "freq", timestep)
    methods = methods or {}
    resampled = form.ds.resample(time=freq)
    count = resampled.count()
    total = resampled.sum(min_count=1)
    data = {}
    for var in form.variables:
        method = methods.get(var, "mean")
        n = count[var]
        if method == "mean":
            value = total[var] / n.where(n > 0)
        elif method == "sum":
            value = total[var]
        elif method in ("min", "max"):
            value = getattr(resampled, method)()[var]
        else:
            raise ValueError(f"unknown aggregation {method!r} for {var}.")
        value.attrs = {**form.ds[var].attrs, "cell_methods": f"time: {method}"}
        data[var] = value.assign_coords({f"{var}_count": n})
    ds = xr.Dataset(data, attrs=dict(form.ds.attrs))
    how = ", ".join(f"{v}: {methods.get(v, 'mean')}" for v in form.variables)
    _record(ds, f"aggregated time to {freq} ({how})")
    return type(form)(ds, form.name)
