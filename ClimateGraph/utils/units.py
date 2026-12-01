"""The unit registry every conversion and every config check uses."""

import pint_xarray

registry = pint_xarray.unit_registry

# Mixing ratios the configs use and pint does not ship.
for _definition in (
    "ppm = 1e-6 = ppmv",
    "ppb = 1e-9 = ppbv",
):
    _name = _definition.split("=")[0].strip()
    if _name not in registry:
        registry.define(_definition)


def check_unit(unit: str) -> None:
    """Raise if ``unit`` is not a unit the registry can parse.

    Parameters
    ----------
    unit : str
        A unit string such as ``"degC"`` or ``"ug/m**3"``.

    Raises
    ------
    ValueError
        If the registry does not know the unit.
    """
    try:
        registry.Unit(unit)
    except Exception as err:
        raise ValueError(f"unknown unit {unit!r} ({err})") from err


def check_length(value: str | float | int) -> None:
    """Raise if ``value`` is not a length: a number of metres or ``"10 km"``.

    Parameters
    ----------
    value : str | float | int
        A bare number (metres) or a quantity string.

    Raises
    ------
    ValueError
        If the string is not a length.
    """
    if isinstance(value, (int, float)):
        return
    try:
        quantity = registry.Quantity(value)
        quantity.to("m")
    except Exception as err:
        raise ValueError(f"{value!r} is not a length ({err})") from err
