"""Reading a v2 source: which files, which stations, which variables, which period."""

import logging

import numpy as np
import pytest

from ClimateGraph.data.forms import Grid, Obs, Points
from ClimateGraph.data.source import Source

from .conftest import grid_file, source


@pytest.fixture
def model(grids):
    return Source(
        "MODEL",
        source(
            reader="defaultgrid",
            path=str(grids / "model_{year}.nc"),
            vars={
                "PM25": "pm25 [ug/m**3]",
                "u10": "u10",
                "v10": "v10",
                "Viento": "= (u10**2 + v10**2)**0.5 [m/s]",
                "O3": {"name": "o3", "unit": "ppb"},
                "NO2": {"name": "no2", "unit": "ppb", "reduce": {"z": "sum"}},
            },
            reduce={"z": {"isel": 0}},
        ),
    )


@pytest.fixture
def dmc(stations):
    return Source(
        "DMC",
        source(
            reader="station-per-file",
            path=str(stations / "{site}.csv"),
            sites={
                "table": str(stations / "stations.csv"),
                "key": "station",
                "id": "nombre",
            },
            vars={"Temperatura": "temperatura [degC]"},
        ),
    )


class TestFiles:
    def test_year_template_takes_the_years_asked(self, model):
        assert [p.name for p in model.files("2019")] == ["model_2019.nc"]
        assert [p.name for p in model.files("1/1/2018 - 31/12/2019")] == [
            "model_2018.nc",
            "model_2019.nc",
        ]

    def test_without_when_it_matches_every_year(self, model):
        assert len(model.files()) == 3

    def test_a_year_with_no_file_is_warned_about(self, model, caplog):
        with caplog.at_level(logging.WARNING):
            files = model.files("2020 .. 2022")
        assert [p.name for p in files] == ["model_2020.nc"]
        assert "no files for 2021, 2022" in caplog.text

    def test_a_path_list_is_pruned_by_each_files_time(self, grids):
        listed = Source(
            "M",
            source(
                reader="defaultgrid",
                path=str(grids / "model_*.nc"),
                vars={"PM25": "pm25"},
            ),
        )
        assert [p.name for p in listed.files("2019-01-01")] == ["model_2019.nc"]

    def test_the_time_offset_moves_the_period_into_file_time(self, tmp_path):
        folder = tmp_path / "g"
        folder.mkdir()
        grid_file(folder / "model_2018.nc", "2018-12-31", 24)
        grid_file(folder / "model_2019.nc", "2019-01-01", 24)
        local = Source(
            "M",
            source(
                reader="defaultgrid",
                path=str(folder / "model_*.nc"),
                vars={"PM25": "pm25"},
                read={"time_offset": -3},
            ),
        )
        # The last hours of local 31 December are already 1 January in the files.
        assert [p.name for p in local.files("2018-12-31")] == [
            "model_2018.nc",
            "model_2019.nc",
        ]

    def test_nothing_to_read(self, model):
        with pytest.raises(ValueError, match="no file to read"):
            model.files("2030")


class TestGridIngest:
    def test_variables_units_and_period(self, model):
        grid = model.ingest(vars=["PM25", "Viento"], when="2019-01-01")
        assert isinstance(grid, Grid)
        assert grid.variables == ["PM25", "Viento"]
        assert grid.unit("Viento") == "m/s"
        assert float(grid.ds["Viento"].isel(time=0, y=0, x=0)) == 5.0
        assert grid.time_extent[0].year == 2019 and grid.ds.sizes["time"] == 24

    def test_an_operations_inputs_are_read_and_dropped(self, model):
        assert "u10" not in model.ingest(vars=["Viento"], when="2018").variables

    def test_reduce_per_variable_over_the_sources(self, model):
        grid = model.ingest(vars=["O3", "NO2"], when="2018-01-01")
        assert grid.ds["O3"].dims == ("time", "y", "x")
        assert float(grid.ds["O3"].isel(time=0, y=0, x=0)) == 1.0  # surface
        assert float(grid.ds["NO2"].isel(time=0, y=0, x=0)) == 6.0  # 1 + 2 + 3

    def test_undeclared_variable(self, model):
        with pytest.raises(ValueError, match="does not declare"):
            model.ingest(vars=["T2"])


class TestStations:
    def test_site_keys_by_id_or_key(self, dmc):
        assert dmc.site_keys(["Quinta Normal", 330030]) == ["330020", "330030"]
        with pytest.raises(ValueError, match="no station 'Quinta'"):
            dmc.site_keys(["Quinta"])

    def test_only_the_stations_asked_are_opened(self, dmc):
        assert [p.name for p in dmc.files(sites=["330020", "330019"])] == [
            "330020.csv",
            "330019.csv",
        ]

    def test_a_station_with_no_file_is_warned_about(self, dmc, caplog):
        with caplog.at_level(logging.WARNING):
            dmc.files(sites=["330020", "999999"])
        assert "station 999999" in caplog.text

    def test_points_named_by_id_keyed_by_code(self, dmc):
        points = dmc.ingest(sites=["330020", "330019"], when="2018-01-01")
        assert isinstance(points, Points)
        assert list(points.ds["site"].values) == ["Quinta Normal", "Cerrillos"]
        assert list(points.ds["station"].values) == ["330020", "330019"]
        assert set(points.ds["network"].values) == {"DMC"}
        assert points.unit("Temperatura") == "degC"
        assert points.ds.sizes["time"] == 24

    def test_repeated_ids(self, dmc, stations):
        table = stations / "stations.csv"
        table.write_text(table.read_text().replace("Pudahuel", "Quinta Normal"))
        with pytest.raises(ValueError, match="more than one station"):
            Source("DMC", dmc.config).ingest()


def test_a_points_source_is_places_without_values(tmp_path):
    points = Source(
        "P",
        source(
            points=[
                {"name": "a", "lat": -33.0, "lon": -70.0},
                {"name": "b", "lat": -34.0, "lon": -71.0},
            ]
        ),
    ).ingest()
    assert isinstance(points, Points)
    assert list(points.ds["site"].values) == ["a", "b"]
    assert points.variables == []


class TestMobile:
    @pytest.fixture
    def mobile(self, tmp_path):
        (tmp_path / "ruta.csv").write_text(
            "fecha,latitud,longitud,pm25\n"
            "2021-06-01 10:05,-33.41,-70.61,15\n"
            "2021-06-01 10:00,-33.40,-70.60,12\n"
            "2021-06-02 08:00,-33.50,-70.70,30\n"
        )
        return Source(
            "MOVIL",
            source(
                reader="mobile-csv",
                path=str(tmp_path / "ruta.csv"),
                vars={"PM25": "pm25 [ug/m**3]"},
                read={"time_col": "fecha"},
            ),
        )

    def test_rows_in_time_order(self, mobile):
        rows = mobile.ingest()
        assert isinstance(rows, Obs)
        assert list(rows.ds["PM25"].values) == [12, 15, 30]
        assert rows.unit("PM25") == "ug/m**3"

    def test_period_on_rows(self, mobile):
        assert mobile.ingest(when="2021-06-01").ds.sizes["obs"] == 2


@pytest.mark.slow
class TestSameAsV1:
    """A migrated v2 source reads what its v1 dataset read, as frozen in tests/v1_frozen.json."""

    @pytest.mark.parametrize(
        "config",
        [
            "test_data/configs/test-definition.yaml",
            "test_data/configs/examples-v1/spatial-overlay.yaml",
        ],
    )
    def test_values_dims_and_units(self, config, monkeypatch):
        import json
        from pathlib import Path

        from ClimateGraph.config import validate
        from ClimateGraph.config.load import _resolve_paths
        from ClimateGraph.config.migrate import migrate_file

        repo = Path(__file__).resolve().parents[2]
        frozen = json.loads((repo / "tests" / "v1_frozen.json").read_text())["reads"][
            config
        ]
        monkeypatch.chdir(repo)
        migrated = migrate_file(repo / config, cwd=repo).config
        _resolve_paths(migrated, (repo / config).parent)
        cfg = validate(migrated)
        for name, old in frozen.items():
            form = Source(name, cfg.sources[name]).ingest()
            for var in form.variables:
                values = form.ds[var].values.astype("float64")
                finite = values[np.isfinite(values)]
                assert list(form.ds[var].dims) == old[var]["dims"]
                assert list(values.shape) == old[var]["shape"]
                assert form.unit(var) == old[var]["unit"]
                assert finite.size == old[var]["count"]
                np.testing.assert_allclose(finite[0], old[var]["first"], rtol=1e-6)
                np.testing.assert_allclose(finite.sum(), old[var]["sum"], rtol=1e-6)
