"""Pieces every block of a v2 control file shares."""

from typing import Annotated, Any

from pydantic import AfterValidator, ConfigDict

from ClimateGraph.utils.dataset_utils import REST_DIM
from ClimateGraph.utils.general_utils import manage_time_interval
from ClimateGraph.utils.units import check_length, check_unit

# Every v2 model refuses keys it does not declare.
STRICT = ConfigDict(extra="forbid")

REDUCE_METHODS = ("mean", "min", "max", "sum")
SELECT_METHODS = ("isel", "sel")

ReduceSpec = dict[str, str | dict[str, Any]]


def check_reduce(spec: ReduceSpec | None, allow_rest: bool) -> ReduceSpec | None:
    """Raise unless ``spec`` is in the v2 ``reduce`` vocabulary.

    Each entry is a method name (``mean``, ``min``, ``max``, ``sum``) or a
    one-key selection (``{isel: 0}``, ``{sel: 850}``). The ``"*"`` entry names
    how leftover dims collapse, which only a plot knows.

    Parameters
    ----------
    spec : ReduceSpec | None
        The mapping as written.
    allow_rest : bool
        Whether ``"*"`` may appear.

    Returns
    -------
    ReduceSpec | None
        ``spec``, unchanged.

    Raises
    ------
    ValueError
        If an entry is not in the vocabulary.
    """
    for dim, entry in (spec or {}).items():
        if dim == REST_DIM:
            if not allow_rest:
                raise ValueError(
                    f"{REST_DIM!r} names how a plot collapses the dims it does not "
                    "draw, so it belongs in a plot's reduce, not at read time."
                )
            if entry not in REDUCE_METHODS:
                raise ValueError(
                    f"reduce {REST_DIM!r} takes one of {list(REDUCE_METHODS)}, "
                    f"not {entry!r}."
                )
            continue
        if isinstance(entry, str):
            if entry not in REDUCE_METHODS:
                raise ValueError(
                    f"reduce {dim!r}: {entry!r} is not one of {list(REDUCE_METHODS)}."
                )
            continue
        if isinstance(entry, dict) and len(entry) == 1:
            ((method, value),) = entry.items()
            if (
                method == "isel"
                and isinstance(value, int)
                and not isinstance(value, bool)
            ):
                continue
            if method == "sel" and value is not None:
                continue
        raise ValueError(
            f"reduce {dim!r}: {entry!r} is not a method name "
            f"({list(REDUCE_METHODS)}), {{isel: <index>}} or {{sel: <label>}}."
        )
    return spec


def _check_interval(value: str) -> str:
    """Raise unless ``value`` is a time interval the engine can read."""
    try:
        manage_time_interval(value)
    except (ValueError, OverflowError) as err:
        raise ValueError(f"{value!r} is not a date or a date range ({err})") from err
    return value


def _check_unit(value: str) -> str:
    check_unit(value)
    return value


def _check_length(value: str | float) -> str | float:
    check_length(value)
    return value


# The written string, checked to parse and kept as written.
Interval = Annotated[str, AfterValidator(_check_interval)]
Unit = Annotated[str, AfterValidator(_check_unit)]
Length = Annotated[str | float, AfterValidator(_check_length)]
