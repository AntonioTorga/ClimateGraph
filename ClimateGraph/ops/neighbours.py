"""Which source places are near each target place, computed once per pair of geometries.

Building the kd-tree is the expensive part of every resample. The result
depends only on the two sets of places, the radius and how many neighbours, so
it is kept: ten plots of one network against one grid build it once.
"""

from __future__ import annotations

import hashlib
import warnings
from collections import OrderedDict

import numpy as np
from pyresample.geometry import SwathDefinition

from ClimateGraph.utils.resample_engine import PyresampleEngine

EARTH_RADIUS_M = 6_371_000.0

_CACHE: OrderedDict = OrderedDict()
_CACHE_SIZE = 64


def _digest(geometry: SwathDefinition) -> str:
    lons = np.ascontiguousarray(geometry.lons, dtype=float)
    lats = np.ascontiguousarray(geometry.lats, dtype=float)
    return hashlib.sha1(
        lons.tobytes() + lats.tobytes() + str(lons.shape).encode()
    ).hexdigest()


def neighbours(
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
        ``(index, distance)``, both ``(n_target, k)``. ``index`` points into the
        source flattened in C order, -1 where there is no neighbour; distances
        are metres, ``inf`` there.
    """
    key = (_digest(source), _digest(target), float(radius), int(k))
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    with warnings.catch_warnings():
        if capped or k >= int(np.prod(source.shape)):
            # Asking for every source place, there cannot be more within the radius.
            warnings.filterwarnings("ignore", message="Possible more than")
        valid_in, valid_out, index, distance = PyresampleEngine(neighbours=k).prepare(
            source, target, radius_of_influence=radius
        )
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
    _CACHE[key] = (result_index, result_distance)
    if len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return result_index, result_distance


def clear() -> None:
    """Forget every kept neighbour search."""
    _CACHE.clear()


def great_circle(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Metres between two sets of places, element-wise."""
    lat1, lon1, lat2, lon2 = (
        np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2)
    )
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def cell_size(lats: np.ndarray, lons: np.ndarray) -> float:
    """The typical distance between neighbouring cells of a 2-D grid, in metres."""
    along_x = great_circle(lats[:, :-1], lons[:, :-1], lats[:, 1:], lons[:, 1:])
    along_y = great_circle(lats[:-1, :], lons[:-1, :], lats[1:, :], lons[1:, :])
    sizes = np.concatenate([along_x.ravel(), along_y.ravel()])
    return float(np.nanmedian(sizes)) if sizes.size else np.nan
