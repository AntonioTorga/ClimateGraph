"""Comparison: put the sources of a plot on one support.

The rule is to sample the dense at the sparse. With rows in the plot, the rows
are the support; with stations, the union of every network's stations; with
only grids, the coarsest grid. ``match.onto`` names the support instead, and
may name a source that is not drawn.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.config.plots import MatchConfig
from ClimateGraph.data.forms import Form, Points
from ClimateGraph.data.variables import to_unit
from ClimateGraph.utils.dataset_utils import _record
from ClimateGraph.utils.units import registry

from ._common import grid_cell_size
from .mask import mask_like
from .regrid import regrid
from .sample import sample_at


def metres(radius) -> float | None:
    """A ``match.radius`` in metres: a bare number is metres already."""
    if radius is None or isinstance(radius, (int, float)):
        return radius
    return float(registry.Quantity(radius).to("m").magnitude)


class Comparison:
    """The ``compare`` and ``match`` of one plot."""

    def __init__(
        self,
        compare: list[str],
        match: MatchConfig | None = None,
        units: dict[str, str | None] | None = None,
        aggregates: dict[str, str] | None = None,
    ):
        """
        Parameters
        ----------
        compare : list[str]
            The sources drawn, in order.
        match : MatchConfig | None
            How they meet; defaults when None.
        units : dict[str, str | None] | None
            Per variable, the unit every source is brought to before meeting.
        aggregates : dict[str, str] | None
            Per variable, how values over a row's period collapse.
        """
        self.compare = list(compare)
        self.match = match or MatchConfig()
        self.units = units or {}
        self.aggregates = aggregates or {}

    def support_of(self, forms: dict[str, Form]) -> list[str]:
        """The source (or the networks) whose places every other source is brought to.

        Raises
        ------
        NotImplementedError
            For two sources of rows: comparing rows with rows comes later.
        """
        if self.match.onto is not None:
            return [self.match.onto]
        kinds = {name: forms[name].kind for name in self.compare}
        rows = [n for n in self.compare if kinds[n] == "obs"]
        if len(rows) > 1:
            raise NotImplementedError(
                f"comparing rows with rows ({rows}) is not supported yet."
            )
        if rows:
            return rows
        stations = [n for n in self.compare if kinds[n] == "points"]
        if stations:
            return stations
        sizes = [grid_cell_size(forms[n]) for n in self.compare]
        coarsest = max(sizes)
        # Within 1 % counts as the same resolution, and then the first one wins.
        return [
            next(
                n
                for n, s in zip(self.compare, sizes, strict=True)
                if s >= 0.99 * coarsest
            )
        ]

    def apply(self, forms: dict[str, Form]) -> dict[str, Form]:
        """Every compared source on the support, in the same units.

        Parameters
        ----------
        forms : dict[str, Form]
            Each compared source's form, plus the ``onto`` source's when it is
            not compared.

        Returns
        -------
        dict[str, Form]
            Per compared source, its data on the support. Stations that are
            part of the support keep their own stations; everything else is
            sampled at the support and, with ``cosample``, masked where the
            support has no value.
        """
        forms = {name: self._in_units(form) for name, form in forms.items()}
        support_names = self.support_of(forms)
        forms = _distinct_sites(
            forms, [n for n in support_names if forms[n].kind == "points"]
        )
        support = (
            _union([forms[n] for n in support_names])
            if len(support_names) > 1
            else forms[support_names[0]]
        )
        radius = metres(self.match.radius)
        dt = pd.Timedelta(self.match.dt) if self.match.dt else None
        out = {}
        for name in self.compare:
            form = forms[name]
            if name in support_names:
                out[name] = form
                continue
            if form.kind == "grid" and support.kind == "grid":
                result = regrid(form, support, radius=radius)
            else:
                result = sample_at(
                    form,
                    support,
                    radius=radius,
                    method=self.match.method,
                    dt=dt,
                    aggregate=self.aggregates,
                )
            if result.kind in ("points", "obs") and support.variables:
                if self.match.cosample:
                    result = mask_like(result, support, dt)
                else:
                    _record(result.ds, f"not co-sampled with {support.name}")
            out[name] = result
        return out

    def _in_units(self, form: Form) -> Form:
        wanted = {v: self.units[v] for v in form.variables if self.units.get(v)}
        if not wanted:
            return form
        ds = form.ds.copy()
        for var, unit in wanted.items():
            ds[var] = to_unit(ds[var], unit)
        return type(form)(ds, form.name)


def _distinct_sites(forms: dict[str, Form], networks: list[str]) -> dict[str, Form]:
    """Rename stations that two networks call the same: ``Pudahuel (SINCA)``."""
    if len(networks) < 2:
        return forms
    seen: dict[str, int] = {}
    for name in networks:
        for site in forms[name].ds["site"].values:
            seen[str(site)] = seen.get(str(site), 0) + 1
    shared = {s for s, n in seen.items() if n > 1}
    if not shared:
        return forms
    renamed = dict(forms)
    for name in networks:
        ds = forms[name].ds
        sites = [
            f"{s} ({name})" if str(s) in shared else str(s) for s in ds["site"].values
        ]
        renamed[name] = Points(ds.assign_coords(site=sites), name)
    return renamed


def _union(networks: list[Form]) -> Points:
    """Every network's stations as one set of places, each with its values and network."""
    variables = sorted({v for f in networks for v in f.variables})
    pieces = []
    for form in networks:
        ds = form.ds[[v for v in form.variables]].reset_coords(drop=True)
        ds = ds.assign_coords(
            site=form.ds["site"].values,
            latitude=("site", form.ds["latitude"].values),
            longitude=("site", form.ds["longitude"].values),
            network=("site", form.ds["network"].values),
        )
        if "time" in form.ds.coords:
            ds = ds.assign_coords(time=form.ds["time"].values)
        dims = ("time", "site") if "time" in ds.dims else ("site",)
        for var in variables:
            if var not in ds:
                ds[var] = (dims, np.full([ds.sizes[d] for d in dims], np.nan))
        pieces.append(ds)
    union = xr.concat(pieces, dim="site", join="outer")
    for var in variables:
        source = next(f for f in networks if var in f.variables)
        union[var].attrs = dict(source.ds[var].attrs)
    return Points(union, "+".join(f.name for f in networks))
