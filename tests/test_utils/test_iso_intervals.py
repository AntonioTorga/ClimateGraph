"""ISO dates and ranges in time intervals, next to the dayfirst form."""

import pandas as pd
import pytest

from ClimateGraph.utils.general_utils import _resolve_interval, manage_time_interval

END_OF_DAY = pd.Timedelta(days=1) - pd.Timedelta(1, "ns")


@pytest.mark.parametrize(
    ("written", "start", "end"),
    [
        ("2015-01-01 .. 2019-12-31", "2015-01-01", "2019-12-31"),
        ("2018-01 .. 2018-08", "2018-01-01", "2018-08-31"),
        ("2015-01-12", "2015-01-12", "2015-01-12"),
        ("1/1/2015 - 31/12/2019", "2015-01-01", "2019-12-31"),
        ("1/2018 to 8/2018", "2018-01-01", "2018-08-31"),
        ("2018", "2018-01-01", "2018-12-31"),
    ],
)
def test_ranges(written, start, end):
    assert manage_time_interval(written) == (
        pd.Timestamp(start),
        pd.Timestamp(end) + END_OF_DAY,
    )


def test_iso_is_read_year_first():
    """dayfirst would read 2015-01-12 as 1 December."""
    start, _ = manage_time_interval("2015-01-12")
    assert (start.month, start.day) == (1, 12)


def test_iso_keeps_resolution():
    assert _resolve_interval("2018-01 .. 2018-08")[2] == "month"
