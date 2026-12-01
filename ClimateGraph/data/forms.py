"""The shapes data takes once read: ``Grid``, ``Points`` and ``Obs``.

A form is a dataset checked to have its shape, with what every operator needs
from it: its geometry, its time extent and the unit of each variable. Units
live in each variable's ``units`` attribute, so they survive a NetCDF round
trip.
"""

from __future__ import annotations

from typing import ClassVar

import numpy as np
import pandas as pd
import xarray as xr
from pyresample.geometry import SwathDefinition

UNITS = "units"
# The period each row of an Obs stands for, as CF writes it: (obs, 2).
BOUNDS = "time_bnds"


class Form:
    """A dataset of one of the three shapes."""

    kind: ClassVar[str]
    geom_dims: ClassVar[tuple[str, ...]]

    def __init__(self, ds: xr.Dataset, name: str):
        self.ds = ds
        self.name = name
        self._check()

    def _check(self) -> None:
        missing = [c for c in ("latitude", "longitude") if c not in self.ds.coords]
        if missing:
            raise ValueError(f"{self.name}: a {self.kind} needs coordinates {missing}.")
        absent = [d for d in self.geom_dims if d not in self.ds.dims]
        if absent:
            raise ValueError(
                f"{self.name}: a {self.kind} needs dimension(s) {absent}; has {list(self.ds.dims)}."
            )

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r}, {dict(self.ds.sizes)})"

    @property
    def variables(self) -> list[str]:
        """The data variables, by canonical name."""
        return list(self.ds.data_vars)

    def unit(self, var: str) -> str | None:
        """The unit a variable is in, or None when it was never declared."""
        return self.ds[var].attrs.get(UNITS)

    @property
    def history(self) -> list[str]:
        """What was done to the data, in order."""
        history = self.ds.attrs.get("history", [])
        return history if isinstance(history, list) else [history]

    @property
    def time_extent(self) -> tuple[pd.Timestamp, pd.Timestamp] | None:
        """First and last time held, or None without a time coordinate."""
        if "time" not in self.ds.coords or self.ds["time"].size == 0:
            return None
        times = self.ds["time"].values
        return pd.Timestamp(times.min()), pd.Timestamp(times.max())

    @property
    def geometry(self) -> SwathDefinition:
        """The places, for resampling: built from the coordinates, no values read."""
        lons = np.asarray(self.ds["longitude"].values)
        lats = np.asarray(self.ds["latitude"].values)
        return SwathDefinition(lons=lons, lats=lats)

    def to_obs(self) -> Obs:
        """The same data as one row per valid value."""
        raise NotImplementedError


class Grid(Form):
    """A field on cells: ``(time, [z], y, x)``, with 2-D latitude and longitude."""

    kind = "grid"
    geom_dims = ("y", "x")

    def to_obs(self) -> Obs:
        """Never: a grid is not unfolded into rows.

        A decade of a regional model is around 10¹¹ rows. To compare a grid
        with rows, sample the grid at the rows (``sample_at``): the result has
        the rows' size, not the grid's.
        """
        raise NotImplementedError(
            f"{self.name}: a grid is never unfolded into rows (a decade of a "
            "regional model is ~10^11 of them). Sample the grid at the rows of "
            "an Obs with sample_at instead."
        )


class Points(Form):
    """Fixed places: ``(time, site)``, with latitude, longitude and network per site."""

    kind = "points"
    geom_dims = ("site",)

    def _check(self) -> None:
        super()._check()
        if "network" not in self.ds.coords:
            raise ValueError(
                f"{self.name}: points need a 'network' coordinate naming each site's source."
            )

    def to_obs(self) -> Obs:
        """One row per site and time where some variable has a value."""
        ds = self.ds
        if "time" not in ds.dims:
            raise ValueError(
                f"{self.name}: points without a time dimension have no rows."
            )
        stacked = ds.stack(obs=("time", "site"))
        if stacked.data_vars:
            valid = np.zeros(stacked.sizes["obs"], dtype=bool)
            for var in stacked.data_vars:
                valid |= np.asarray(stacked[var].notnull().values)
            stacked = stacked.isel(obs=valid)
        rows = stacked.reset_index("obs")
        rows = rows.assign_coords(
            {
                c: ("obs", np.asarray(rows[c].values))
                for c in ("time", "site")
                if c in rows.coords
            }
        )
        return Obs(rows, self.name)


class Obs(Form):
    """Rows, each with its own place and time: ``(obs)``."""

    kind = "obs"
    geom_dims = ("obs",)

    def _check(self) -> None:
        super()._check()
        if "time" not in self.ds.coords:
            raise ValueError(f"{self.name}: obs need a 'time' coordinate on every row.")
        wrong = [
            c for c in ("time", "latitude", "longitude") if self.ds[c].dims != ("obs",)
        ]
        if wrong:
            raise ValueError(
                f"{self.name}: {wrong} must be coordinates of every row (dims ('obs',))."
            )

    def to_obs(self) -> Obs:
        return self

    @property
    def periods(self) -> tuple[np.ndarray, np.ndarray] | None:
        """Start and end of the period each row stands for; None when rows are instants."""
        if BOUNDS not in self.ds.variables:
            return None
        bounds = self.ds[BOUNDS].values
        return bounds[:, 0], bounds[:, 1]


class Reduced(Form):
    """Data whose places were collapsed: a series, or one value per time."""

    kind = "reduced"
    geom_dims = ()

    def _check(self) -> None:
        return None

    @property
    def geometry(self):
        raise ValueError(f"{self.name}: reduced data has no places left.")

    def to_obs(self) -> Obs:
        raise ValueError(f"{self.name}: reduced data has no places to be rows of.")


FORMS: dict[str, type[Form]] = {
    "grid": Grid,
    "points": Points,
    "obs": Obs,
    "reduced": Reduced,
}


def form_kind(topology: str) -> str:
    """The form a reader's topology reads into."""
    return {"regulargrid": "grid", "pointsurface": "points", "obs": "obs"}[
        topology.lower()
    ]
