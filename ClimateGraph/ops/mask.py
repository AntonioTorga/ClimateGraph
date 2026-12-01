"""mask_like: co-sampling — keep a value only where the other side has one."""

from __future__ import annotations

import pandas as pd

from ClimateGraph.data.forms import Form
from ClimateGraph.utils.dataset_utils import _record

from ._common import time_step


def mask_like(form: Form, like: Form, dt: pd.Timedelta | None = None) -> Form:
    """``form`` with NaN wherever ``like`` has no valid value of the same variable.

    Both must be on the same support: the same stations or the same rows. For
    stations whose times differ (hourly model, 15-minute stations), a time of
    ``form`` counts as covered when ``like`` has a valid value within ``dt``;
    None is half of ``form``'s time step.

    Raises
    ------
    ValueError
        If the two are not stations or rows of the same support.
    """
    if form.kind != like.kind or form.kind not in ("points", "obs"):
        raise ValueError(
            f"co-sampling needs two forms on one support of stations or rows; got {form.kind} and {like.kind}."
        )
    dim = "site" if form.kind == "points" else "obs"
    if form.kind == "obs" and form.ds.sizes["obs"] != like.ds.sizes["obs"]:
        raise ValueError(f"{form.name} and {like.name} are not on the same rows.")
    ds = form.ds.copy()
    for var in form.variables:
        if var not in like.ds.data_vars:
            continue
        valid = like.ds[var].notnull()
        if form.kind == "points":
            valid = valid.reindex(site=form.ds["site"].values, fill_value=False)
            if "time" in form.ds.dims and not valid["time"].equals(form.ds["time"]):
                step = (
                    dt
                    if dt is not None
                    else (time_step(form.ds["time"].values) or pd.Timedelta(0)) / 2
                )
                covered = valid.astype(float).reindex(
                    time=form.ds["time"].values, method="nearest", tolerance=step
                )
                valid = covered.fillna(0) > 0.5
        else:
            valid = valid.drop_vars(
                [c for c in valid.coords if c != dim], errors="ignore"
            )
        attrs = dict(ds[var].attrs)
        ds[var] = ds[var].where(valid.values if form.kind == "obs" else valid)
        ds[var].attrs = attrs
    _record(ds, f"co-sampled with {like.name}")
    return type(form)(ds, form.name)
