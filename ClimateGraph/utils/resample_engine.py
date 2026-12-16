"""Spatial resampling: every move of values from one set of places to another.

Sampling a grid at stations or rows, pairing stations, regridding and binning
rows into cells all go through a :class:`ResampleEngine`. The operators in
:mod:`ClimateGraph.ops` decide what moves where and handle time; the engine
finds each target place's neighbours, weighs them, and gathers or averages the
values there.

A backend supplies only the neighbour search (:meth:`ResampleEngine._search`);
the cache, the weights, gathering and averaging are shared.
:class:`PyresampleEngine` searches a KD-tree with pyresample.
"""

from __future__ import annotations

import hashlib
import warnings
from abc import ABC, abstractmethod
from collections import OrderedDict
from typing import ClassVar

import numpy as np
import xarray as xr
from pyresample import kd_tree
from pyresample.geometry import SwathDefinition

from .registry import RegistryMixin

DEFAULT_ENGINE = "pyresample"

# Neighbours a gaussian weighs.
GAUSSIAN_NEIGHBOURS = 8


def _digest(geometry: SwathDefinition) -> str:
    lons = np.ascontiguousarray(geometry.lons, dtype=float)
    lats = np.ascontiguousarray(geometry.lats, dtype=float)
    return hashlib.sha1(
        lons.tobytes() + lats.tobytes() + str(lons.shape).encode()
    ).hexdigest()


def _without_place_coords(field: xr.DataArray, along: str) -> xr.DataArray:
    return field.drop_vars([c for c in field.coords if along in field[c].dims])


class ResampleEngine(RegistryMixin, ABC):
    """Finds neighbours between two sets of places and moves values along them.

    The search is kept per pair of geometries, radius and neighbour count: ten
    plots of one network against one grid search once. Use :func:`get_engine`
    for the shared instance, so every operator shares the kept searches.
    """

    registry: ClassVar[dict[str, type]] = {}
    cache_size: ClassVar[int] = 64

    def __init__(self):
        self._cache: OrderedDict = OrderedDict()

    def neighbours(
        self,
        source: SwathDefinition,
        target: SwathDefinition,
        radius: float,
        k: int = 1,
        capped: bool = False,
    ) -> tuple[np.ndarray, np.ndarray]:
        """For each target place, the flat index of its ``k`` nearest source places.

        Parameters
        ----------
        source, target : SwathDefinition
            The places searched and the places searched for.
        radius : float
            Metres; a source place farther than this is no neighbour.
        k : int
            Neighbours per target place.
        capped : bool
            ``k`` is a deliberate cap (a gaussian's neighbours), so more places
            within the radius is expected rather than worth a warning.

        Returns
        -------
        tuple[np.ndarray, np.ndarray]
            ``(index, distance)``, both ``(n_target, k)``. ``index`` points into
            the source flattened in C order, -1 where there is no neighbour;
            distances are metres, ``inf`` there.
        """
        key = (_digest(source), _digest(target), float(radius), int(k))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        result = self._search(source, target, float(radius), int(k), capped)
        self._cache[key] = result
        if len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)
        return result

    @abstractmethod
    def _search(
        self,
        source: SwathDefinition,
        target: SwathDefinition,
        radius: float,
        k: int,
        capped: bool,
    ) -> tuple[np.ndarray, np.ndarray]:
        """The backend's search, uncached; same contract as :meth:`neighbours`."""

    def clear(self) -> None:
        """Forget every kept neighbour search."""
        self._cache.clear()

    def nearest(
        self, source: SwathDefinition, target: SwathDefinition, radius: float
    ) -> np.ndarray:
        """For each target place, the flat index of its nearest source place; -1 if none."""
        return self.neighbours(source, target, radius, 1)[0][:, 0]

    def weighted(
        self,
        source: SwathDefinition,
        target: SwathDefinition,
        radius: float,
        method: str = "nearest",
        sigma: float | None = None,
    ) -> tuple[np.ndarray, np.ndarray | None]:
        """Each target place's neighbours and their weights, for :meth:`gather`.

        Parameters
        ----------
        source, target : SwathDefinition
            The places searched and the places searched for.
        radius : float
            Metres.
        method : str
            ``nearest``: one neighbour, no weights. ``gaussian``: up to
            ``GAUSSIAN_NEIGHBOURS``, weighted ``exp(-d**2 / (2 * sigma**2))``.
        sigma : float | None
            Metres; required for ``gaussian``.

        Returns
        -------
        tuple[np.ndarray, np.ndarray | None]
            ``(index, weights)``, both ``(n_target, k)``; weights are None for
            ``nearest``.
        """
        if method == "nearest":
            return self.neighbours(source, target, radius, 1)[0], None
        if method != "gaussian":
            raise ValueError(
                f"unknown sampling method {method!r}; use nearest or gaussian."
            )
        if sigma is None:
            raise ValueError("a gaussian needs sigma, in metres.")
        index, distance = self.neighbours(
            source, target, radius, GAUSSIAN_NEIGHBOURS, capped=True
        )
        weights = np.where(index >= 0, np.exp(-(distance**2) / (2 * sigma**2)), 0.0)
        return index, weights

    @staticmethod
    def gather(
        field: xr.DataArray,
        index: np.ndarray,
        weights: np.ndarray | None = None,
        along: str = "cell",
        dims: tuple[str, ...] = ("target",),
        shape: tuple[int, ...] | None = None,
        **indexers,
    ) -> xr.DataArray:
        """``field``'s values at each target place.

        Indexes lazily: a dask-backed field stays lazy.

        Parameters
        ----------
        field : xr.DataArray
            The source values, with the source places on ``along`` in the order
            ``index`` counts them.
        index : np.ndarray
            ``(n_target, k)`` from :meth:`neighbours` or :meth:`weighted`.
        weights : np.ndarray | None
            ``(n_target, k)``; None takes the first neighbour.
        along : str
            The source places' dimension.
        dims : tuple[str, ...]
            The dimensions the target places take in the result.
        shape : tuple[int, ...] | None
            Their sizes; None is one dimension of ``n_target``.
        **indexers
            Indexers applied pointwise with the places, such as each row's time.

        Returns
        -------
        xr.DataArray
            ``along`` replaced by ``dims``, with no coordinate of the source
            places. NaN where a target place has no neighbour, or only NaN ones.
        """
        field = _without_place_coords(field, along)
        shape = tuple(shape) if shape is not None else (len(index),)
        if weights is None:
            first = index[:, 0].reshape(shape)
            picked = field.isel(
                {along: xr.DataArray(np.maximum(first, 0), dims=dims), **indexers}
            )
            return picked.where(xr.DataArray(first >= 0, dims=dims))
        near_dims = (*dims, "near")
        near = field.isel(
            {
                along: xr.DataArray(
                    np.maximum(index, 0).reshape(*shape, -1), dims=near_dims
                ),
                **indexers,
            }
        )
        w = xr.DataArray(weights.reshape(*shape, -1), dims=near_dims).where(
            near.notnull(), 0.0
        )
        total = w.sum("near")
        return ((near.fillna(0.0) * w).sum("near") / total).where(total > 0)

    @staticmethod
    def average_into(
        field: xr.DataArray,
        target: np.ndarray,
        shape: tuple[int, ...],
        along: str = "cell",
        dims: tuple[str, ...] = ("y", "x"),
    ) -> xr.DataArray:
        """The mean of the source places that fall in each target place.

        Parameters
        ----------
        field : xr.DataArray
            The source values, with the source places on ``along``.
        target : np.ndarray
            ``(n_source,)``: the flat index of the target place each source
            place falls in, -1 for none; :meth:`nearest` with the roles swapped.
        shape : tuple[int, ...]
            The target places' sizes along ``dims``.
        along : str
            The source places' dimension.
        dims : tuple[str, ...]
            The dimensions the target places take in the result.

        Returns
        -------
        xr.DataArray
            ``along`` replaced by ``dims``; NaN where no source place falls.
        """
        n_target = int(np.prod(shape))
        attrs = dict(field.attrs)
        kept = _without_place_coords(field, along).assign_coords(target=(along, target))
        kept = kept.isel({along: np.flatnonzero(target >= 0)})
        means = kept.groupby("target").mean().reindex(target=np.arange(n_target))
        lead = [d for d in means.dims if d != "target"]
        ordered = means.transpose(*lead, "target")
        out = xr.DataArray(
            ordered.data.reshape((*ordered.shape[:-1], *shape)),
            dims=(*lead, *dims),
            attrs=attrs,
        )
        return out.assign_coords(
            {
                c: means[c]
                for c in means.coords
                if means[c].dims and set(means[c].dims) <= set(lead)
            }
        )


class PyresampleEngine(ResampleEngine):
    """Searches a KD-tree with pyresample."""

    aliases: ClassVar[list[str]] = ["pyresample"]

    def _search(self, source, target, radius, k, capped):
        with warnings.catch_warnings():
            if capped or k >= int(np.prod(source.shape)):
                # Asking for every source place, there cannot be more within the radius.
                warnings.filterwarnings("ignore", message="Possible more than")
            valid_in, valid_out, index, distance = kd_tree.get_neighbour_info(
                source, target, radius_of_influence=radius, neighbours=k
            )
        # pyresample counts only the valid places; map back to the full flat order.
        n_target = int(np.prod(target.shape))
        index = np.asarray(index).reshape(len(index), -1)
        distance = np.asarray(distance, dtype=float).reshape(len(distance), -1)
        to_flat = np.flatnonzero(np.asarray(valid_in).ravel())
        found = index < len(to_flat)
        flat = np.where(found, to_flat[np.minimum(index, max(len(to_flat) - 1, 0))], -1)
        result_index = np.full((n_target, k), -1, dtype=np.int64)
        result_distance = np.full((n_target, k), np.inf)
        rows = np.flatnonzero(np.asarray(valid_out).ravel())
        result_index[rows] = flat
        result_distance[rows] = np.where(found, distance, np.inf)
        return result_index, result_distance


_SHARED: dict[type, ResampleEngine] = {}


def get_engine(name: str = DEFAULT_ENGINE) -> ResampleEngine:
    """The shared engine of that name, so its kept searches serve every operator."""
    cls = ResampleEngine.get_class(name)
    if cls not in _SHARED:
        _SHARED[cls] = cls()
    return _SHARED[cls]
