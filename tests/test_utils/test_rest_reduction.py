"""The ``dim_reduce`` entry that collapses whatever a figure does not draw."""

from __future__ import annotations

import numpy as np
import pytest
import xarray as xr

from ClimateGraph.utils.dataset_utils import (
    REST_DIM,
    dim_reduction,
    rest_reduction,
)
from ClimateGraph.utils.general_utils import ReductionMethodEnum


class TestRestReduction:
    def test_nothing_declared_means_mean(self):
        assert rest_reduction(None) is ReductionMethodEnum.mean
        assert rest_reduction({}) is ReductionMethodEnum.mean
        assert rest_reduction({"z": "max"}) is ReductionMethodEnum.mean

    @pytest.mark.parametrize("spelling", ["max", {"method": "max"}])
    def test_both_spellings_of_an_entry_work(self, spelling):
        assert rest_reduction({REST_DIM: spelling}) is ReductionMethodEnum.max

    def test_selecting_is_refused(self):
        """There is no index to select by on a dimension nobody named."""
        with pytest.raises(ValueError, match="takes a reduction"):
            rest_reduction({REST_DIM: {"method": "isel", "value": 0}})

    def test_an_unknown_method_is_refused(self):
        with pytest.raises(ValueError):
            rest_reduction({REST_DIM: "averge"})


class TestDimReductionIgnoresTheRestEntry:
    def test_the_star_is_not_treated_as_a_dimension(self):
        """It names the leftovers, which only the plot layer can resolve."""
        ds = xr.Dataset(
            {"v": (("time", "z"), np.arange(6.0).reshape(3, 2))},
            coords={"time": [1, 2, 3], "z": [0, 1]},
        )
        out = dim_reduction(ds, {REST_DIM: "max", "z": "mean"})
        assert set(out.dims) == {"time"}
