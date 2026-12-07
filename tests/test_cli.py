from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from ClimateGraph.cli import app

runner = CliRunner()

SAMPLE_YAML = """
analysis:
  output_path: ./test_data/results
  debug: True

data:
  WRF_D02:
    path: ./test_data/data/wrf-*
    topology: RegularGrid
    reader: wrf
    vars:
      Temperatura:
        name: T2
        unit: kelvin
      Presion:
        name: PSFC
        unit: pascal
  DMC:
    path: ./test_data/data/dmc-2010-2019.nc
    topology: PointSurface
    reader: dmc
    vars:
      Temperatura:
        name: temperatura
        unit: degC
      Presion:
        name: presionEstacion
        unit: hectopascal

plots:
  Timeseries:
    type: timeseries
    time: 1/1/2019 - 28/2/2019
    timestep: D
    data: [DMC, WRF_D02]
    vars: [Temperatura, Presion]
"""


@pytest.mark.slow
def test_run_command(tmp_path):
    f = tmp_path / "config.yaml"
    f.write_text(SAMPLE_YAML)

    result = runner.invoke(app, ["run", str(f)])
    print(result.stdout)
    assert result.exit_code == 0


def test_run_command_nonexistent_file():
    result = runner.invoke(app, ["run", "nonexistent.yaml"])
    assert result.exit_code != 0


def test_debug_flag_passed_through(tmp_path):
    f = tmp_path / "config.yaml"
    f.write_text(SAMPLE_YAML)

    with patch("ClimateGraph.cli.AppKernel.run") as mock_run:
        result = runner.invoke(app, ["run", str(f), "--debug"])
        assert result.exit_code == 0
        mock_run.assert_called_once_with(
            f.resolve(), debug_override=True, verbose_override=False
        )


def test_debug_flag_omitted_defaults_false(tmp_path):
    f = tmp_path / "config.yaml"
    f.write_text(SAMPLE_YAML)

    with patch("ClimateGraph.cli.AppKernel.run") as mock_run:
        result = runner.invoke(app, ["run", str(f)])
        assert result.exit_code == 0
        mock_run.assert_called_once_with(
            f.resolve(), debug_override=False, verbose_override=False
        )


V2_YAML = """
environment:
  output: out
variables:
  PM25: ug/m**3
sources:
  MODEL:
    reader: defaultgrid
    path: {model}
    vars:
      PM25: pm25 [ug/m**3]
plots:
  mapa:
    type: spatial-map
    source: MODEL
    when: [1/6/2021, 2/6/2021]
"""


def write_v2(tmp_path, **changes):
    model = (
        Path(__file__).resolve().parents[1] / "docs" / "examples" / "data" / "model.nc"
    )
    text = V2_YAML.format(model=model)
    for old, new in changes.items():
        text = text.replace(old, new)
    path = tmp_path / "v2.yaml"
    path.write_text(text)
    return path


class TestCheck:
    def test_valid(self, tmp_path):
        result = runner.invoke(app, ["check", str(write_v2(tmp_path))])
        assert result.exit_code == 0, result.output
        assert "mapa" in result.output
        assert "Total: 2 figure(s)" in result.output

    def test_invalid(self, tmp_path):
        result = runner.invoke(
            app, ["check", str(write_v2(tmp_path, **{"source: MODEL": "data: MODEL"}))]
        )
        assert result.exit_code == 1
        assert "plots.mapa.data: Extra inputs are not permitted" in result.output

    def test_missing_files(self, tmp_path):
        path = write_v2(tmp_path)
        path.write_text(path.read_text().replace("model.nc", "nothing.nc"))
        result = runner.invoke(app, ["check", str(path)])
        assert result.exit_code == 1
        assert "no file matches" in result.output


class TestMigrate:
    def test_to_stdout(self, tmp_path):
        v1 = tmp_path / "v1.yaml"
        v1.write_text(SAMPLE_YAML)
        result = runner.invoke(app, ["migrate", str(v1)])
        assert result.exit_code == 0, result.output
        assert "environment:" in result.output
        assert "sources:" in result.output

    def test_to_a_file_that_exists(self, tmp_path):
        v1 = tmp_path / "v1.yaml"
        v1.write_text(SAMPLE_YAML)
        out = tmp_path / "v2.yaml"
        out.write_text("x")
        result = runner.invoke(app, ["migrate", str(v1), "-o", str(out)])
        assert result.exit_code == 1
        assert "not overwriting" in result.output


def test_run_draws_a_v2_file(tmp_path):
    result = runner.invoke(app, ["run", str(write_v2(tmp_path))])
    assert result.exit_code == 0, result.output
    assert len(list((tmp_path / "out" / "mapa").glob("*.jpg"))) == 2


def test_run_reports_an_invalid_v2_file(tmp_path):
    path = write_v2(tmp_path, **{"source: MODEL": "data: MODEL"})
    result = runner.invoke(app, ["run", str(path)])
    assert result.exit_code == 1
    assert "plots.mapa.data: Extra inputs are not permitted" in result.output


def test_check_prints_the_plan(tmp_path):
    result = runner.invoke(app, ["check", str(write_v2(tmp_path)), "--plan"])
    assert result.exit_code == 0, result.output
    assert "Plan: 1 read(s)" in result.output
    assert "read MODEL: PM25; 1/6/2021 + 2/6/2021" in result.output


class TestCache:
    def test_process_saves_and_graph_draws_from_it(self, tmp_path):
        path = write_v2(tmp_path)
        result = runner.invoke(app, ["process", str(path)])
        assert result.exit_code == 0, result.output
        assert list((tmp_path / "out" / "cache").glob("red_MODEL_PM25_*.nc"))
        assert not (tmp_path / "out" / "mapa").exists()
        result = runner.invoke(app, ["graph", str(path)])
        assert result.exit_code == 0, result.output
        assert len(list((tmp_path / "out" / "mapa").glob("*.jpg"))) == 2

    def test_graph_without_a_cache_says_what_is_missing(self, tmp_path):
        result = runner.invoke(app, ["graph", str(write_v2(tmp_path))])
        assert result.exit_code == 1
        assert "run `ClimateGraph process` first" in result.output
        assert "red_MODEL_PM25_20210601" in result.output

    def test_check_plan_marks_what_is_saved(self, tmp_path):
        path = write_v2(tmp_path)
        before = runner.invoke(app, ["check", str(path), "--plan"])
        assert "0 of 2 step(s) saved" in before.output
        runner.invoke(app, ["process", str(path)])
        after = runner.invoke(app, ["check", str(path), "--plan"])
        assert "2 of 2 step(s) saved" in after.output

    def test_process_takes_only_v2(self, tmp_path):
        f = tmp_path / "config.yaml"
        f.write_text(SAMPLE_YAML)
        result = runner.invoke(app, ["process", str(f)])
        assert result.exit_code == 1
        assert "takes a v2 control file" in result.output
