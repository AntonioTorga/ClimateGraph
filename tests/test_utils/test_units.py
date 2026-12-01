"""The shared unit registry."""

import pytest

from ClimateGraph.utils.units import check_length, check_unit, registry


def test_mixing_ratios_are_defined():
    assert registry.Quantity(1, "ppm").to("ppb").magnitude == pytest.approx(1000)
    check_unit("ppbv")


@pytest.mark.parametrize(
    "unit", ["degC", "kelvin", "ug/m**3", "W/m**2", "percent", "knot", "hPa"]
)
def test_units_the_configs_use(unit):
    check_unit(unit)


@pytest.mark.parametrize("unit", ["degc", "ug/m3"])
def test_unknown_units(unit):
    with pytest.raises(ValueError, match="unknown unit"):
        check_unit(unit)


def test_lengths():
    check_length(5000)
    check_length("10 km")
    with pytest.raises(ValueError, match="is not a length"):
        check_length("10 s")
