import numpy as np
import pytest
import xarray as xr
from pandas.tseries.frequencies import to_offset

from ClimateGraph.utils.dataset_utils import (
    apply_operation,
    change_unit,
    dim_reduction,
    drop_nan_points,
)
from ClimateGraph.utils.general_utils import TimeUnitEnum

RESAMPLEABLE = [u for u in TimeUnitEnum if u.freq is not None]
BUCKETS_ONLY = [u for u in TimeUnitEnum if u.freq is None]


class TestHistory:
    def test_change_unit_records(self):
        import numpy as np

        xa = xr.DataArray(np.array([273.15]), dims="time", name="T")
        out = change_unit(xa, "kelvin", "degC")
        assert "history" in out.attrs
        assert any("kelvin" in e and "degC" in e for e in out.attrs["history"])

    def test_apply_operation_records(self):
        import numpy as np

        xa = xr.DataArray(np.array([1.0, 2.0]), dims="time", name="x")
        out = apply_operation("*2", {"x": xa})
        assert "history" in out.attrs
        assert any("computed:" in e for e in out.attrs["history"])


class TestDimReduction:
    def test_isel_drops_dim(self):
        ds = xr.Dataset({"T": (("time", "z", "x"), np.ones((3, 4, 5)))})
        result = dim_reduction(ds, {"z": {"method": "isel", "value": 0}})
        assert "z" not in result.dims
        assert result["T"].shape == (3, 5)

    def test_sel_selects_label(self):
        da = xr.DataArray(
            np.arange(12).reshape(3, 4),
            dims=("time", "z"),
            coords={"z": [0.0, 1.0, 2.0, 3.0]},
        )
        result = dim_reduction(da, {"z": {"method": "sel", "value": 2.0}})
        assert "z" not in result.dims

    def test_string_shorthand_reduces(self):
        ds = xr.Dataset({"T": (("time", "z"), np.ones((3, 4)))})
        result = dim_reduction(ds, {"z": "mean"})
        assert "z" not in result.dims

    def test_skips_missing_dim(self):
        ds = xr.Dataset({"T": (("time", "x"), np.ones((3, 5)))})
        result = dim_reduction(ds, {"z": "mean"})
        assert set(result.dims) == {"time", "x"}

    def test_records_history(self):
        ds = xr.Dataset({"T": (("time", "z"), np.ones((3, 4)))})
        result = dim_reduction(ds, {"z": {"method": "isel", "value": 0}}, name="test")
        assert any("selected z=0" in e for e in result.attrs["history"])


class TestTimeUnits:
    @pytest.mark.parametrize("unit", RESAMPLEABLE)
    def test_every_resampleable_unit_is_a_valid_pandas_frequency(self, unit):
        # "Q" and "Y" were removed in pandas 3.0 in favour of "QE"/"YE", so a
        # member can be accepted by the config and still fail at resample time.
        assert to_offset(unit.freq) is not None

    @pytest.mark.parametrize("unit", BUCKETS_ONLY)
    def test_a_bucket_only_unit_is_not_offered_as_a_frequency(self, unit):
        assert unit.freq is None


class TestChangeUnit:
    def test_kelvin_to_celsius(self):
        xa = xr.DataArray(
            np.array([273.15, 283.15, 293.15]),
            dims="time",
            name="T",
        )
        out = change_unit(xa, "kelvin", "degC")
        np.testing.assert_allclose(out.values, [0.0, 10.0, 20.0])

    def test_same_unit_short_circuits(self):
        xa = xr.DataArray(np.array([1.0, 2.0]), dims="time", name="T")
        out = change_unit(xa, "kelvin", "kelvin")
        assert out is xa  # short-circuit returns the same object

    def test_coords_preserved(self):
        xa = xr.DataArray(
            np.array([0.0, 100.0]),
            dims="time",
            coords={"time": [0, 1]},
            name="T",
        )
        out = change_unit(xa, "kelvin", "degC")
        assert "time" in out.coords


class TestApplyOperation:
    def _xa(self):
        return xr.DataArray(
            np.array([1.0, 2.0, 3.0]),
            dims="time",
            coords={"time": [0, 1, 2]},
            name="PM25",
        )

    def _vars(self):
        return {"x": self._xa()}

    def test_leading_operator_shorthand_multiply(self):
        out = apply_operation("*3", self._vars())
        np.testing.assert_allclose(out.values, [3.0, 6.0, 9.0])

    def test_leading_operator_divide(self):
        out = apply_operation("/2", self._vars())
        np.testing.assert_allclose(out.values, [0.5, 1.0, 1.5])

    def test_power_shorthand(self):
        # "**2" starts with "*", so the shorthand expands to "x**2".
        out = apply_operation("**2", self._vars())
        np.testing.assert_allclose(out.values, [1.0, 4.0, 9.0])

    def test_explicit_x_expression(self):
        out = apply_operation("x / 48 * 24.45", self._vars())
        np.testing.assert_allclose(out.values, np.array([1.0, 2.0, 3.0]) / 48 * 24.45)

    def test_negative_constant_via_unary(self):
        # "*-0.8" -> "x*-0.8"; the -0.8 is UnaryOp(USub, 0.8), not a literal.
        out = apply_operation("*-0.8", self._vars())
        np.testing.assert_allclose(out.values, np.array([1.0, 2.0, 3.0]) * -0.8)

    def test_name_and_coords_preserved(self):
        out = apply_operation("*3", self._vars())
        assert out.name == "PM25"
        assert "time" in out.coords

    def test_references_other_variables_by_name(self):
        a = xr.DataArray(np.array([1.0, 2.0]), dims="time", name="A")
        b = xr.DataArray(np.array([3.0, 4.0]), dims="time", name="B")
        out = apply_operation("A + B", {"A": a, "B": b})
        np.testing.assert_allclose(out.values, [4.0, 6.0])

    def test_unknown_name_raises(self):
        with pytest.raises(ValueError, match="unknown variable 'y'"):
            apply_operation("x + y", self._vars())

    @pytest.mark.parametrize(
        "bad",
        ["__import__('os')", "x.values", "foo * 2", "x + y"],
    )
    def test_rejects_non_arithmetic(self, bad):
        with pytest.raises(ValueError):
            apply_operation(bad, self._vars())


class TestDropNanPoints:
    def test_drops_only_nan_valued_entries(self):
        lons = np.array([1.0, 2.0, 3.0])
        lats = np.array([10.0, 20.0, 30.0])
        vals = np.array([5.0, np.nan, 7.0])

        out_lons, out_lats, out_vals = drop_nan_points(lons, lats, vals)

        assert out_lons.tolist() == [1.0, 3.0]
        assert out_lats.tolist() == [10.0, 30.0]
        assert out_vals.tolist() == [5.0, 7.0]

    def test_no_nans_returns_everything(self):
        lons, lats, vals = (np.array([1.0, 2.0]),) * 3
        out_lons, _, _ = drop_nan_points(lons, lats, vals)
        assert out_lons.tolist() == [1.0, 2.0]

    def test_all_nan_returns_empty(self):
        lons = np.array([1.0, 2.0])
        lats = np.array([3.0, 4.0])
        vals = np.array([np.nan, np.nan])
        out_lons, out_lats, out_vals = drop_nan_points(lons, lats, vals)
        assert out_lons.size == out_lats.size == out_vals.size == 0
