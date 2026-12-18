"""What each reader declares for a v2 `read:` block, and finding a reader by name."""

import pytest
from pydantic import ValidationError

from ClimateGraph.reader import Reader


@pytest.mark.parametrize(
    ("name", "cls"),
    [
        ("wrf", "Wrf"),
        ("CHIMERE", "Chimere"),
        ("station-per-file", "StationPerFileReader"),
        ("dmc", "DMC"),
    ],
)
def test_lookup_without_topology(name, cls):
    assert Reader.lookup(name).__name__ == cls


def test_lookup_unknown():
    with pytest.raises(ValueError, match="Known readers"):
        Reader.lookup("wrff")


def test_base_options():
    options = Reader.lookup("wrf").Options(
        time_offset=-3, chunks={"time": 24}, open_engine="h5netcdf"
    )
    assert options.load_mode == "safe"
    with pytest.raises(ValidationError):
        Reader.lookup("wrf").Options(time_col="t")


def test_csv_options():
    assert Reader.lookup("single-file").Options(time_col="fecha").time_col == "fecha"
    with pytest.raises(ValidationError, match="var_files"):
        Reader.lookup("variable-per-file").Options()


def test_which_readers_take_a_station_table():
    assert Reader.lookup("station-per-file").sites_table
    assert not Reader.lookup("dmc").sites_table
    assert not Reader.lookup("wrf").sites_table
