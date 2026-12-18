"""The mobile-station reader: one row per measurement."""

import pytest

from ClimateGraph.reader import Reader
from ClimateGraph.reader.reader.reader import ReadSpec

READER = Reader.lookup("mobile-csv")


def read(tmp_path, text, **extras):
    path = tmp_path / "ruta.csv"
    path.write_text(text)
    vars_ = {"PM25": {"name": "pm25", "unit": "ug/m**3", "operation": None}}
    return READER.read(ReadSpec(paths=[path], vars=vars_, extras=extras))


def test_rows_with_their_place_and_time(tmp_path):
    ds = read(tmp_path, "time,lat,lon,pm25,co\n2021-06-01 10:00,-33.4,-70.6,12,1\n")
    assert dict(ds.sizes) == {"obs": 1}
    assert {"time", "latitude", "longitude"} <= set(ds.coords)
    assert list(ds.data_vars) == ["PM25"]


def test_header_spellings_and_time_column(tmp_path):
    ds = read(
        tmp_path,
        "fecha,Latitud,LONGITUD,pm25\n2021-06-01,-33.4,-70.6,12\n",
        time_col="fecha",
    )
    assert float(ds["latitude"][0]) == -33.4


def test_without_a_time_column(tmp_path):
    with pytest.raises(ValueError, match="no time column"):
        read(tmp_path, "when,lat,lon,pm25\n2021-06-01,-33.4,-70.6,12\n")


def test_topology_and_options():
    assert READER.topology == "Obs"
    assert {"time_col", "lat_col", "lon_col"} <= set(READER.Options.model_fields)
