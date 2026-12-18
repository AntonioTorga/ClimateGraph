"""A ``where`` entry applied to a form.

A selection keeps fewer places and never changes the support: a grid keeps its
cells and masks the ones left out, stations and rows are dropped. Every key of
an entry is a constraint, and a place has to meet all of them.
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import MultiPoint, MultiPolygon, Polygon

from ClimateGraph.config.selection import WhereConfig
from ClimateGraph.data.forms import Form, Grid, Obs, Points
from ClimateGraph.data.stations import StationTable
from ClimateGraph.utils.dataset_utils import _record
from ClimateGraph.utils.table_utils import norm_key


def footprint(form: Form):
    """The area a form covers.

    A grid's is the ring of its outer cells, followed cell by cell, so a
    projected grid's curved edges are kept; its latitude-longitude box would
    include corners the grid does not reach. Stations and rows cover their
    convex hull.
    """
    lats = np.asarray(form.ds["latitude"].values)
    lons = np.asarray(form.ds["longitude"].values)
    if isinstance(form, Grid):
        ring_lats = np.concatenate(
            [lats[0, :], lats[1:, -1], lats[-1, -2::-1], lats[-2:0:-1, 0]]
        )
        ring_lons = np.concatenate(
            [lons[0, :], lons[1:, -1], lons[-1, -2::-1], lons[-2:0:-1, 0]]
        )
        return shapely.make_valid(Polygon(zip(ring_lons, ring_lats, strict=True)))
    return MultiPoint(list(zip(lons.ravel(), lats.ravel(), strict=True))).convex_hull


class Selection:
    """One entry of ``where:``."""

    def __init__(self, name: str, config: WhereConfig):
        self.name = name
        self.config = config
        self._shape = None

    def __repr__(self) -> str:
        return f"Selection({self.name!r})"

    def apply(
        self,
        form: Form,
        stations: StationTable | None = None,
        clip: dict[str, Form] | None = None,
    ) -> Form:
        """``form`` restricted to the places this entry names.

        Parameters
        ----------
        form : Form
            The data to restrict.
        stations : StationTable | None
            The table of the network ``form`` comes from, to resolve station
            names and codes.
        clip : dict[str, Form] | None
            Forms by source name, for ``clip_to``.

        Returns
        -------
        Form
            The same kind of form, with fewer stations or rows, or with the
            cells outside masked.

        Raises
        ------
        ValueError
            If a station attribute is not a coordinate of the data, or the
            ``clip_to`` source was not given.
        """
        keep = None
        if (
            self.config.sites is not None
            and isinstance(form, (Points, Obs))
            and "site" in form.ds.coords
        ):
            keep = self._sites(form, stations)
        area = self._area(clip)
        if area is not None:
            inside = shapely.contains_xy(
                area, form.ds["longitude"].values, form.ds["latitude"].values
            )
            if isinstance(form, Grid):
                masked = form.ds.copy()
                mask = form.ds["latitude"].copy(data=inside)
                for var in masked.data_vars:
                    masked[var] = masked[var].where(mask)
                    masked[var].attrs = form.ds[var].attrs
                _record(masked, f"selected {self.name}")
                return Grid(masked, form.name)
            keep = inside if keep is None else keep & inside
        if keep is None:
            return form
        dim = "site" if isinstance(form, Points) else "obs"
        selected = form.ds.isel({dim: np.flatnonzero(keep)})
        _record(selected, f"selected {self.name}")
        return type(form)(selected, form.name)

    def _sites(self, form: Form, stations: StationTable | None) -> np.ndarray:
        """Which stations (or rows of stations) meet ``sites``."""
        ds = form.ds
        sites = self.config.sites
        if isinstance(sites, dict):
            keep = np.ones(ds["site"].size, dtype=bool)
            for column, wanted in sites.items():
                if column not in ds.coords:
                    raise ValueError(
                        f"where.{self.name}: {form.name} has no station attribute "
                        f"{column!r} (has {sorted(c for c in ds.coords if ds[c].dims == ds['site'].dims)})."
                    )
                values = {
                    norm_key(v)
                    for v in (wanted if isinstance(wanted, list) else [wanted])
                }
                keep &= np.array([norm_key(v) in values for v in ds[column].values])
            return keep
        wanted = {norm_key(v) for v in sites}
        if stations is not None:
            for value in sites:
                wanted |= {norm_key(stations.keys[i]) for i in stations.match(value)}
                wanted |= {norm_key(stations.ids[i]) for i in stations.match(value)}
        candidates = [ds["site"].values]
        if stations is not None and stations.key_column in ds.coords:
            candidates.append(ds[stations.key_column].values)
        return np.array(
            [
                any(norm_key(c[i]) in wanted for c in candidates)
                for i in range(ds["site"].size)
            ]
        )

    def _area(self, clip: dict[str, Form] | None):
        """The intersection of the entry's geometric constraints; None without any."""
        shapes = []
        if self.config.polygon is not None:
            rings = self.config.polygon
            rings = [rings] if isinstance(rings[0], tuple) else rings
            shapes.append(MultiPolygon([Polygon(r) for r in rings]))
        if self.config.shapefile is not None:
            shapes.append(self._shapefile())
        if self.config.clip_to is not None:
            if not clip or self.config.clip_to not in clip:
                raise ValueError(
                    f"where.{self.name}: clip_to needs the form of {self.config.clip_to!r}."
                )
            shapes.append(footprint(clip[self.config.clip_to]))
        if not shapes:
            return None
        area = shapes[0]
        for shape in shapes[1:]:
            area = area.intersection(shape)
        return area

    def _shapefile(self):
        if self._shape is None:
            spec = self.config.shapefile
            frame = gpd.read_file(spec.path)
            if frame.crs is not None and not frame.crs.is_geographic:
                frame = frame.to_crs(4326)
            wanted = {
                norm_key(v)
                for v in (spec.value if isinstance(spec.value, list) else [spec.value])
            }
            rows = frame[frame[spec.field].map(norm_key).isin(wanted)]
            if rows.empty:
                known = sorted(map(str, frame[spec.field].unique()))[:10]
                raise ValueError(
                    f"where.{self.name}: no {spec.field} = {spec.value!r} in {spec.path} (has {known})."
                )
            self._shape = rows.union_all()
        return self._shape
