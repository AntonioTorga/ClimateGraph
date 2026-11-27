"""How a figure gets its name, from the control file down to the path.

The config key for a fanned-out station is synthesised (``estacion__330020``)
and says nothing on a title. A dataset that declares ``station_name`` points
at the sidecar column holding the readable name, and that name reaches both
the title and the filename.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import yaml

from ClimateGraph.appkernel import AppKernel
from ClimateGraph.utils.control_model import ControlFile
from ClimateGraph.utils.parser import _station_labels

STATIONS = {
    "330020": "Quinta Normal",
    "330030": "Peñalolén",
}


@pytest.fixture
def station_dataset(tmp_path):
    """Three days of hourly temperature for two stations, plus a sidecar."""
    obs = tmp_path / "obs"
    obs.mkdir()
    times = pd.date_range("2020-01-01", periods=72, freq="h")
    for index, code in enumerate(STATIONS):
        pd.DataFrame(
            {"time": times, "temperatura": 15.0 + index + np.arange(72) / 24}
        ).to_csv(obs / f"{code}.csv", index=False)

    meta = tmp_path / "stations.csv"
    pd.DataFrame(
        {
            # Integers, as a real sidecar has them, against the string
            # filename stems on the data side.
            "station": [int(c) for c in STATIONS],
            "latitud": [-33.44, -33.49],
            "longitud": [-70.68, -70.54],
            "nombre": list(STATIONS.values()),
        }
    ).to_csv(meta, index=False)
    return tmp_path


def _control(tmp_path, **data_overrides) -> dict:
    data = {
        "path": [str(tmp_path / "obs" / f"{code}.csv") for code in STATIONS],
        "topology": "PointSurface",
        "reader": "station-per-file",
        "metadata": str(tmp_path / "stations.csv"),
        "station_key": "station",
        "station_name": "nombre",
        "time_col": "time",
        "vars": {"Temperatura": {"name": "temperatura", "unit": "degC"}},
    }
    data.update(data_overrides)
    return {
        "analysis": {"output_path": str(tmp_path / "out")},
        "data": {"DMC": data},
        "domains": {
            "estacion": {
                "type": "attr",
                "field_name": "site",
                "field_value": list(STATIONS),
                "one_for_each": True,
            }
        },
        "plots": {
            "serie": {
                "type": "timeseries",
                "data": ["DMC"],
                "domains": ["estacion"],
                "timestep": "D",
                "vars": {"Temperatura": "degC"},
                "title": "DMC - {domain}",
            }
        },
    }


class TestStationLabels:
    def test_the_map_is_built_from_the_sidecar(self, station_dataset):
        valid = ControlFile.model_validate(_control(station_dataset))
        assert _station_labels(valid.data) == STATIONS

    def test_a_dataset_declaring_nothing_contributes_nothing(self, station_dataset):
        control = _control(station_dataset)
        del control["data"]["DMC"]["station_name"]
        valid = ControlFile.model_validate(control)
        assert _station_labels(valid.data) == {}

    def test_a_missing_column_fails_before_any_data_is_read(self, station_dataset):
        """At parse time, so the run does not die half-way through."""
        valid = ControlFile.model_validate(
            _control(station_dataset, station_name="no_existe")
        )
        with pytest.raises(ValueError, match="station_name 'no_existe' not in"):
            _station_labels(valid.data)

    def test_a_name_with_no_sidecar_to_read_it_from_fails(self, station_dataset):
        control = _control(station_dataset)
        del control["data"]["DMC"]["metadata"]
        valid = ControlFile.model_validate(control)
        with pytest.raises(ValueError, match="no metadata sidecar"):
            _station_labels(valid.data)


class TestFiguresAreNamedReadably:
    def _run(self, tmp_path, control) -> list[str]:
        path = tmp_path / "cfg.yaml"
        path.write_text(yaml.safe_dump(control))
        AppKernel().run(path)
        return sorted(p.name for p in (tmp_path / "out" / "serie").glob("*.jpg"))

    def test_each_station_gets_its_own_readable_file(self, station_dataset):
        names = self._run(station_dataset, _control(station_dataset))
        # Accents folded so the name survives a filesystem, case kept.
        assert names == [
            "ts-Penalolen-Temperatura-start_end.jpg",
            "ts-Quinta-Normal-Temperatura-start_end.jpg",
        ]

    def test_without_a_declared_name_the_config_key_is_kept(self, station_dataset):
        control = _control(station_dataset)
        del control["data"]["DMC"]["station_name"]
        names = self._run(station_dataset, control)
        assert names == [
            "ts-estacion__330020-Temperatura-start_end.jpg",
            "ts-estacion__330030-Temperatura-start_end.jpg",
        ]

    def test_a_literal_filename_no_longer_collides(self, station_dataset):
        """Two stations used to write one path and only the last survived."""
        control = _control(station_dataset)
        control["plots"]["serie"]["filename"] = "serie"
        names = self._run(station_dataset, control)
        assert names == ["serie-Penalolen.jpg", "serie-Quinta-Normal.jpg"]

    def test_a_template_places_the_name_where_it_was_asked_for(self, station_dataset):
        control = _control(station_dataset)
        control["plots"]["serie"]["filename"] = "{domain}/{var}"
        self._run(station_dataset, control)
        out = station_dataset / "out" / "serie"
        assert (out / "Quinta-Normal" / "Temperatura.jpg").exists()
        assert (out / "Penalolen" / "Temperatura.jpg").exists()

    def test_domain_key_still_reaches_a_template(self, station_dataset):
        """The handle stays available for whoever needs names to stay put."""
        control = _control(station_dataset)
        control["plots"]["serie"]["filename"] = "{domain_key}"
        names = self._run(station_dataset, control)
        assert names == ["estacion__330020.jpg", "estacion__330030.jpg"]
