"""Decorations (the ``decorations:`` block): resolution and config rules.

Drawing them is tested in ``tests/test_products/test_decorations.py``.
"""

from __future__ import annotations

import matplotlib as mpl
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from pydantic import ValidationError

mpl.use("Agg")

from ClimateGraph.plot.decorator import Decorator
from ClimateGraph.plot.decorators import (
    HLine,
    HLineConfig,
    VLine,
    VLineConfig,
    _reference_value,
)
from ClimateGraph.utils.general_utils import ReferenceEnum, expand


@pytest.fixture
def series():
    """A 1-D array over time with a known shape: min 0.0, max 9.0, mean 4.5."""
    return xr.DataArray(
        np.arange(10, dtype=float),
        dims="time",
        coords={"time": pd.date_range("2019-01-01", periods=10, freq="D")},
    )


class TestDecoratorRegistry:
    def test_canonical_names_registered(self):
        assert Decorator.get_decorator_class("hline") is HLine
        assert Decorator.get_decorator_class("vline") is VLine

    def test_aliases_registered(self):
        assert Decorator.get_decorator_class("threshold") is HLine
        assert Decorator.get_decorator_class("marker") is VLine

    def test_shared_abstract_base_is_not_addressable(self):
        # The Line base carries styling only; naming it in a control file could
        # never work, so the registry must not offer it.
        assert Decorator.check_decorator_class("line") is False


class TestReferenceValue:
    def test_literal_number_passes_through(self):
        assert _reference_value(None, 50.0) == 50.0

    @pytest.mark.parametrize(
        ("statistic", "expected"),
        [("mean", 4.5), ("median", 4.5), ("min", 0.0), ("max", 9.0), ("p90", 8.1)],
    )
    def test_statistics(self, series, statistic, expected):
        got = _reference_value(series, ReferenceEnum(statistic))
        assert got == pytest.approx(expected)

    def test_statistics_ignore_nans(self):
        data = xr.DataArray(np.array([1.0, np.nan, 3.0]), dims="time")
        assert _reference_value(data, ReferenceEnum.mean) == pytest.approx(2.0)

    def test_argmax_returns_the_coordinate_not_the_value(self, series):
        # The point of argmax for a vline: *where* the peak is, not how big.
        got = _reference_value(series, ReferenceEnum.argmax, coord="time")
        assert got == np.datetime64("2019-01-10")

    def test_argmin_returns_the_coordinate(self, series):
        got = _reference_value(series, ReferenceEnum.argmin, coord="time")
        assert got == np.datetime64("2019-01-01")

    def test_date_string_is_read_dayfirst(self):
        got = _reference_value(None, "6/1/2019")
        assert (got.day, got.month) == (6, 1)

    def test_statistic_without_data_is_rejected(self):
        with pytest.raises(ValueError, match="no dataset was given"):
            _reference_value(None, ReferenceEnum.mean)

    def test_argmax_without_coord_is_rejected(self, series):
        with pytest.raises(ValueError, match="needs 'x'"):
            _reference_value(series, ReferenceEnum.argmax)

    def test_argmax_with_mismatched_coord_is_rejected(self):
        data = xr.DataArray(
            np.arange(6.0).reshape(3, 2),
            dims=("time", "site"),
            coords={"time": pd.date_range("2019-01-01", periods=3)},
        )
        with pytest.raises(ValueError, match="one-to-one"):
            _reference_value(data, ReferenceEnum.argmax, coord="time")

    def test_bool_is_not_a_position(self, series):
        with pytest.raises(TypeError):
            _reference_value(series, True)


class TestLineConfigs:
    def test_named_statistic_beats_the_date_branch(self):
        # "mean" is a plain str too; the smart union would otherwise take it as
        # a date and never reach the enum.
        cfg = HLineConfig(type="hline", dataset="d", at="mean")
        assert cfg.at is ReferenceEnum.mean

    def test_number_stays_a_number(self):
        assert HLineConfig(type="hline", at=50).at == 50.0

    def test_unrecognised_string_is_kept_as_a_date(self):
        assert VLineConfig(type="vline", at="15/6/2021").at == "15/6/2021"

    def test_statistic_requires_a_dataset(self):
        with pytest.raises(ValidationError, match="statistics of the data"):
            HLineConfig(type="hline", at="p95")

    def test_literal_needs_no_dataset(self):
        assert HLineConfig(type="hline", at=50).dataset is None

    def test_argextreme_requires_x(self):
        with pytest.raises(ValidationError, match="argmax/argmin"):
            VLineConfig(type="vline", dataset="d", at="argmax")

    def test_styling_flows_through_model_extra(self):
        cfg = HLineConfig(type="hline", at=50, color="red", linestyle=":")
        assert cfg.model_extra == {"color": "red", "linestyle": ":"}
        assert HLine("p", cfg).style == {"color": "red", "linestyle": ":"}

    def test_only_labelled_lines_want_a_legend(self):
        assert HLine("p", HLineConfig(type="hline", at=50)).wants_legend is False
        labelled = HLineConfig(type="hline", at=50, label="Norma")
        assert HLine("p", labelled).wants_legend is True


class TestLineExpansion:
    def test_list_of_positions_fans_out(self):
        cfg = HLineConfig(type="hline", dataset="d", at=[50, "mean", "p95"])
        positions = [one.at for _, one in expand(cfg)]
        assert positions == [50.0, ReferenceEnum.mean, ReferenceEnum.p95]

    def test_single_position_yields_one(self):
        assert len(expand(HLineConfig(type="hline", at=50))) == 1

    def test_slot_token_is_the_statistic_name(self):
        # Feeds `label: "Obs {at}"`; a bare enum would format as
        # "ReferenceEnum.mean".
        slots, _ = expand(HLineConfig(type="hline", dataset="d", at=["mean"]))[0]
        assert slots["at"] == "mean"

    def test_styling_is_shared_by_every_expansion(self):
        cfg = HLineConfig(type="hline", dataset="d", at=["mean", "max"], color="red")
        assert all(one.model_extra["color"] == "red" for _, one in expand(cfg))


class TestDecorationReductionKnob:
    """`dim_reduce` is how a decoration says what to collapse and how."""

    def test_the_replacement_is_accepted(self):
        cfg = HLineConfig(type="hline", at="mean", dataset="D", dim_reduce={"*": "max"})
        assert cfg.dim_reduce == {"*": "max"}
