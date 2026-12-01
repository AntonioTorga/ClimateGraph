"""The variable catalog and unit conversion."""

import logging

import xarray as xr

from ClimateGraph.config.variables import VariableConfig
from ClimateGraph.data.variables import Catalog, to_unit


def test_catalog():
    catalog = Catalog(
        {"T": "degC", "P": VariableConfig(unit="mm", aggregate="sum"), "X": None}
    )
    assert catalog.unit("T") == "degC"
    assert catalog.aggregate("P") == "sum"
    assert catalog.aggregate("T") == "mean"
    assert catalog.unit("X") is None
    assert list(catalog) == ["T", "P", "X"]


def test_conversion_records_the_new_unit():
    da = xr.DataArray([273.15], dims="t", name="T", attrs={"units": "K"})
    out = to_unit(da, "degC")
    assert float(out[0]) == 0.0
    assert out.attrs["units"] == "degC"


def test_no_unit_asked_leaves_it():
    da = xr.DataArray([1.0], dims="t", name="T", attrs={"units": "K"})
    assert to_unit(da, None) is da


def test_an_unknown_native_unit_is_warned_about(caplog):
    da = xr.DataArray([1.0], dims="t", name="Q")
    with caplog.at_level(logging.WARNING):
        assert to_unit(da, "degC") is da
    assert "Q: drawn in degC was asked for" in caplog.text
