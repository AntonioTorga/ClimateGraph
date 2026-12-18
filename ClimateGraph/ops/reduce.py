"""reduce: collapse named dimensions."""

from __future__ import annotations

from ClimateGraph.data.forms import Form, Reduced
from ClimateGraph.utils.dataset_utils import dim_reduction


def reduce(form: Form, spec: dict) -> Form:
    """``form`` with the dimensions of ``spec`` reduced or selected.

    ``spec`` is the ``reduce`` vocabulary (``mean``, ``sum``, ``{isel: 0}``...).
    Collapsing a dimension of the places (``site``, ``y``/``x``, ``obs``) leaves
    no places: the result is ``Reduced``. Units survive.
    """
    attrs = {var: dict(form.ds[var].attrs) for var in form.variables}
    ds = dim_reduction(
        form.ds, {d: s for d, s in spec.items() if d != "*"}, name=form.name
    )
    for var, kept in attrs.items():
        if var in ds:
            ds[var].attrs = kept
    if all(d in ds.dims for d in form.geom_dims):
        return type(form)(ds, form.name)
    return Reduced(ds, form.name)
