"""Reading v2 files: extends, relative paths, plots.defaults and error reporting."""

import pytest
import yaml

from ClimateGraph.config import ConfigError, load_config


def write(path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return path


@pytest.fixture
def base_file(tmp_path, base):
    base["sources"]["WRF"]["path"] = "wrf/{year}/*.nc"
    base["environment"]["output"] = "out"
    return write(tmp_path / "base.yaml", base)


class TestPaths:
    def test_relative_to_the_file(self, base_file, tmp_path):
        cfg = load_config(base_file)
        assert cfg.environment.output == tmp_path / "out"
        assert cfg.sources["WRF"].path == str(tmp_path / "wrf/{year}/*.nc")

    def test_absolute_paths_stay(self, base_file):
        assert load_config(base_file).sources["DMC"].path == "/data/dmc.nc"


class TestExtends:
    def test_merges_and_overrides(self, base_file, tmp_path):
        sub = tmp_path / "runs"
        sub.mkdir()
        child = write(
            sub / "2018.yaml",
            {
                "extends": "../base.yaml",
                "environment": {"output": "out2018"},
                "plots": {"serie": {"when": "2018"}},
            },
        )
        cfg = load_config(child)
        assert cfg.environment.output == sub / "out2018"
        # Paths written in the parent stay relative to the parent.
        assert cfg.sources["WRF"].path == str(tmp_path / "wrf/{year}/*.nc")
        assert cfg.plots["serie"].when == "2018"
        assert cfg.plots["serie"].compare == ["DMC", "WRF"]

    def test_cycle(self, tmp_path):
        write(tmp_path / "a.yaml", {"extends": "b.yaml"})
        write(tmp_path / "b.yaml", {"extends": "a.yaml"})
        with pytest.raises(ConfigError, match="extends cycle"):
            load_config(tmp_path / "a.yaml")


class TestPlotDefaults:
    def test_merged_under_every_plot(self, tmp_path, base):
        base["plots"] = {
            "defaults": {
                "type": "timeseries",
                "compare": ["DMC", "WRF"],
                "style": {"figsize": [12, 4]},
            },
            "mensual": {"timestep": "month", "vars": ["Temperatura"]},
            "anual": {
                "timestep": "year",
                "vars": ["Temperatura"],
                "style": {"dpi": 100},
            },
        }
        cfg = load_config(write(tmp_path / "c.yaml", base))
        assert set(cfg.plots) == {"mensual", "anual"}
        assert cfg.plots["anual"].style == {"figsize": [12, 4], "dpi": 100}
        assert cfg.plots["mensual"].compare == ["DMC", "WRF"]

    def test_unknown_default(self, tmp_path, base):
        base["plots"]["defaults"] = {"domains": ["RM"]}
        with pytest.raises(
            ConfigError,
            match=r"plots.defaults.domains: no plot type has this key. \(in v2: where\)",
        ):
            load_config(write(tmp_path / "c.yaml", base))

    def test_matplotlib_default(self, tmp_path, base):
        base["plots"]["defaults"] = {"figsize": [1, 2]}
        with pytest.raises(ConfigError, match="belongs under style"):
            load_config(write(tmp_path / "c.yaml", base))


class TestErrors:
    def test_every_problem_with_its_location(self, tmp_path, base):
        base["variables"]["Temperatura"] = "degc"
        base["sources"]["WRF"]["dim_reduce"] = {"z": "mean"}
        with pytest.raises(ConfigError) as info:
            load_config(write(tmp_path / "c.yaml", base))
        lines = str(info.value).splitlines()
        assert (
            "variables.Temperatura: unknown unit 'degc' ('degc' is not defined in the unit registry)"
            in lines
        )
        assert (
            "sources.WRF.dim_reduce: Extra inputs are not permitted (in v2: reduce)"
            in lines
        )
        assert len(lines) == 2

    def test_bad_yaml(self, tmp_path):
        (tmp_path / "c.yaml").write_text("sources: {W: {vars: {T: T2 [K]}}}\n")
        with pytest.raises(ConfigError, match="not valid yaml"):
            load_config(tmp_path / "c.yaml")

    def test_a_v1_file_points_at_migrate(self, tmp_path):
        write(tmp_path / "v1.yaml", {"analysis": {"output_path": "x"}, "data": {}})
        with pytest.raises(ConfigError, match="ClimateGraph migrate"):
            load_config(tmp_path / "v1.yaml")

    def test_anchor_holders_are_ignored(self, tmp_path, base):
        base[".anchors"] = {"anything": 1}
        load_config(write(tmp_path / "c.yaml", base))


class TestMessages:
    def test_data_hint_depends_on_where_it_is(self, tmp_path, base):
        base["data"] = {}
        base["plots"]["serie"]["data"] = ["DMC"]
        with pytest.raises(ConfigError) as info:
            load_config(write(tmp_path / "c.yaml", base))
        lines = str(info.value).splitlines()
        assert "data: Extra inputs are not permitted (in v2: sources)" in lines
        assert (
            "plots.serie.data: Extra inputs are not permitted (in v2: compare, or source in a map)"
            in lines
        )

    def test_a_bad_operation_is_one_clean_line(self, tmp_path, base):
        base["sources"]["WRF"]["vars"]["X"] = "= exp(T2)"
        with pytest.raises(ConfigError) as info:
            load_config(write(tmp_path / "c.yaml", base))
        (line,) = str(info.value).splitlines()
        assert line.startswith(
            "sources.WRF.vars.X: variable '= exp(T2)': Unsupported operation"
        )
        assert "Value error" not in line
