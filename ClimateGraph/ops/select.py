"""select: keep the periods and places asked for."""

from __future__ import annotations

import numpy as np

from ClimateGraph.data.forms import Form, Obs
from ClimateGraph.data.source import windows_of
from ClimateGraph.data.stations import StationTable
from ClimateGraph.selection import Selection
from ClimateGraph.utils.dataset_utils import _record


def select(
    form: Form,
    when: str | list[str] | None = None,
    where: Selection | None = None,
    stations: StationTable | None = None,
    clip: dict[str, Form] | None = None,
) -> Form:
    """``form`` restricted to ``when`` and to ``where``.

    A row with a period is kept when its period overlaps one of ``when``'s;
    everything else is kept when its time falls in one.

    Parameters
    ----------
    form : Form
        The data.
    when : str | list[str] | None
        Periods, as a plot writes them.
    where : Selection | None
        A ``where`` entry.
    stations : StationTable | None
        The network's table, for ``where`` by station name or code.
    clip : dict[str, Form] | None
        Forms by source name, for ``where`` with ``clip_to``.
    """
    if when is not None and "time" in form.ds.coords:
        windows = windows_of(when)
        ds = form.ds
        if isinstance(form, Obs) and form.periods is not None:
            starts, ends = form.periods
            keep = np.zeros(ds.sizes["obs"], dtype=bool)
            for a, b in windows:
                keep |= (starts <= np.datetime64(b)) & (ends >= np.datetime64(a))
        else:
            times = ds["time"].values
            keep = np.zeros(times.shape, dtype=bool)
            for a, b in windows:
                keep |= (times >= np.datetime64(a)) & (times <= np.datetime64(b))
        ds = ds.isel({ds["time"].dims[0]: np.flatnonzero(keep)})
        _record(ds, f"selected when {when}")
        form = type(form)(ds, form.name)
    if where is not None:
        form = where.apply(form, stations, clip)
    return form
