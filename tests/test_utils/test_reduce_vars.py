"""Reducing dimensions for the whole dataset, overridden per variable."""

import numpy as np
import xarray as xr

from ClimateGraph.utils.dataset_utils import dim_reduction, reduce_vars
from ClimateGraph.utils.general_utils import ReductionMethodEnum


def dataset():
    levels = np.arange(1.0, 4.0)[None, :, None] * np.ones((2, 3, 4))
    return xr.Dataset(
        {
            "O3": (("time", "z", "y"), levels),
            "NO2": (("time", "z", "y"), levels),
            "T2": (("time", "y"), np.zeros((2, 4))),
        },
        coords={"z": [0, 1, 2]},
    )


def test_the_shorthand_selection():
    assert float(dim_reduction(dataset(), {"z": {"isel": 2}})["O3"][0, 0]) == 3.0
    assert float(dim_reduction(dataset(), {"z": {"sel": 1}})["O3"][0, 0]) == 2.0


def test_a_variable_overrides_the_dataset():
    out = reduce_vars(dataset(), {"z": {"isel": 0}}, {"NO2": {"reduce": {"z": "sum"}}})
    assert float(out["O3"][0, 0]) == 1.0
    assert float(out["NO2"][0, 0]) == 6.0
    assert out["T2"].dims == ("time", "y")
    # Two variables selecting differently would clash on the scalar coord.
    assert "z" not in out.coords


def test_skip_leaves_a_dimension_alone():
    out = reduce_vars(dataset(), {"z": "mean", "time": "mean"}, None, skip=("time",))
    assert out["O3"].dims == ("time", "y")


def test_without_per_variable_entries_it_is_dim_reduction():
    ds = dataset()
    assert reduce_vars(ds, None, None) is ds
    xr.testing.assert_identical(
        reduce_vars(ds, {"z": "max"}, {"O3": {"name": "o3"}}),
        dim_reduction(ds, {"z": "max"}),
    )


def test_sum_of_nothing_is_nan():
    da = xr.DataArray([[np.nan, np.nan], [1.0, np.nan]], dims=("a", "z"))
    np.testing.assert_array_equal(dim_reduction(da, {"z": "sum"}).values, [np.nan, 1.0])
    assert ReductionMethodEnum("sum").func is not None
