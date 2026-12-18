"""The v2 schema: each block refuses what it does not know and checks what it can."""

import pytest

from ClimateGraph.config import ConfigError, validate
from ClimateGraph.config.sources import parse_var


def errors_of(data) -> str:
    with pytest.raises(ConfigError) as info:
        validate(data)
    return str(info.value)


class TestValid:
    def test_the_base_file_validates(self, base):
        cfg = validate(base)
        assert cfg.sources["WRF"].form == "grid"
        assert cfg.sources["DMC"].form == "points"
        assert cfg.environment.log == "info"
        assert cfg.environment.figure.format == "jpg"

    def test_a_lone_string_compare_is_a_list(self, base):
        base["plots"]["serie"]["compare"] = "DMC"
        assert validate(base).plots["serie"].compare == ["DMC"]


class TestEnvironment:
    def test_unknown_key(self, base):
        base["environment"]["verbose"] = True
        assert "environment.verbose: Extra inputs are not permitted" in errors_of(base)

    def test_log_level(self, base):
        base["environment"]["log"] = "loud"
        assert "environment.log" in errors_of(base)


class TestVariables:
    def test_unit_shorthand_and_long_form(self, base):
        cfg = validate(base)
        assert cfg.variables["Temperatura"] == "degC"
        assert cfg.variables["PM25"].aggregate == "mean"

    def test_unknown_unit(self, base):
        base["variables"]["Temperatura"] = "degc"
        assert "variables.Temperatura: unknown unit 'degc'" in errors_of(base)

    def test_mixing_ratios_are_units(self, base):
        base["variables"]["O3"] = "ppb"
        base["variables"]["CO"] = "ppm"
        validate(base)

    def test_aggregate(self, base):
        base["variables"]["Precip"] = {"unit": "mm", "aggregate": "sum"}
        assert validate(base).variables["Precip"].aggregate == "sum"
        base["variables"]["Precip"] = {"unit": "mm", "aggregate": "median"}
        assert "variables.Precip.aggregate" in errors_of(base)

    def test_an_empty_entry_keeps_the_native_unit(self, base):
        base["variables"]["Presion"] = None
        assert validate(base).variables["Presion"] is None


class TestVarForms:
    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("T2 [K]", {"name": "T2", "unit": "K"}),
            ("T2", {"name": "T2"}),
            (
                "= (U10**2 + V10**2)**0.5 [m/s]",
                {"operation": "(U10**2 + V10**2)**0.5", "unit": "m/s"},
            ),
            ("= *3", {"operation": "*3"}),
        ],
    )
    def test_short_forms(self, written, expected):
        assert parse_var(written).model_dump(exclude_none=True) == expected

    def test_the_model_keeps_what_was_written(self, base):
        assert validate(base).sources["WRF"].vars["Temperatura"] == "T2 [K]"

    def test_long_form_with_reduce(self, base):
        base["sources"]["WRF"]["vars"]["O3"] = {
            "name": "O3",
            "unit": "ppb",
            "reduce": {"z": {"isel": 0}},
        }
        validate(base)

    def test_bad_unit_in_short_form(self, base):
        base["sources"]["WRF"]["vars"]["Temperatura"] = "T2 [kelvinn]"
        assert "kelvinn" in errors_of(base)

    def test_operation_names_only_declared_variables(self, base):
        base["sources"]["WRF"]["vars"]["W"] = "= (U10**2 + V10**2)**0.5 [m/s]"
        assert "operation references ['U10', 'V10']" in errors_of(base)

    def test_operation_syntax(self, base):
        base["sources"]["WRF"]["vars"]["W"] = "= exp(T2)"
        assert "only arithmetic" in errors_of(base)

    def test_rest_entry_is_not_read_time(self, base):
        base["sources"]["WRF"]["reduce"] = {"*": "max"}
        assert "belongs in a plot's reduce" in errors_of(base)

    def test_v1_selection_form_is_refused(self, base):
        base["sources"]["WRF"]["reduce"] = {"z": {"method": "isel", "value": 0}}
        assert "{isel: <index>}" in errors_of(base)


class TestSources:
    def test_unknown_reader(self, base):
        base["sources"]["WRF"]["reader"] = "wrff"
        assert "No reader named 'wrff'" in errors_of(base)

    def test_read_options_are_the_readers(self, base):
        base["sources"]["WRF"]["read"] = {"time_offset": -3, "open_engine": "h5netcdf"}
        validate(base)
        base["sources"]["WRF"]["read"] = {"time_ofset": -3}
        assert "read.time_ofset" in errors_of(base)

    def test_variable_per_file_needs_var_files(self, base):
        base["sources"]["Q"] = {
            "reader": "variable-per-file",
            "path": "/q/*.csv",
            "sites": {"table": "/q/meta.xlsx"},
        }
        assert "read.var_files: Field required" in errors_of(base)

    def test_csv_readers_need_a_station_table(self, base):
        base["sources"]["S"] = {"reader": "station-per-file", "path": "/s/{site}.csv"}
        assert "reads stations from a table" in errors_of(base)

    def test_grid_readers_take_no_station_table(self, base):
        base["sources"]["WRF"]["sites"] = {"table": "/t.csv"}
        assert "does not take a station table" in errors_of(base)

    def test_path_placeholders(self, base):
        base["sources"]["WRF"]["path"] = "/w/{day}/*.nc"
        assert "uses ['day']" in errors_of(base)

    def test_site_placeholder_needs_sites(self, base):
        base["sources"]["DMC"]["path"] = "/d/{site}.nc"
        assert "uses {site} but the source has no sites" in errors_of(base)

    def test_topology_is_gone(self, base):
        base["sources"]["WRF"]["topology"] = "RegularGrid"
        assert "topology: Extra inputs are not permitted (in v2: nothing" in errors_of(
            base
        )

    def test_points_source(self, base):
        base["sources"]["P"] = {"points": [{"name": "a", "lat": -33.4, "lon": -70.6}]}
        assert validate(base).sources["P"].form == "points"

    def test_points_source_is_only_points(self, base):
        base["sources"]["P"] = {"points": "/p.csv", "vars": ["x"]}
        assert "only its points" in errors_of(base)


class TestWhere:
    def test_entry_forms(self, base):
        base["where"] = {
            "tres": {"sites": [330020, "330030"]},
            "RM": {"sites": {"region": 13}},
            "caja": {"polygon": [[-71, -34], [-70, -34], [-70, -33]]},
            "rm_en_grilla": {"sites": {"region": 13}, "clip_to": "WRF"},
        }
        cfg = validate(base)
        assert cfg.where["rm_en_grilla"].clip_to == "WRF"

    def test_empty_entry(self, base):
        base["where"] = {"nada": {}}
        assert "at least one of" in errors_of(base)

    def test_clip_to_names_a_source(self, base):
        base["where"] = {"g": {"clip_to": "CHIMERE"}}
        assert "unknown source 'CHIMERE'" in errors_of(base)


class TestPlots:
    def test_unknown_source(self, base):
        base["plots"]["serie"]["compare"] = ["DMC", "SINCA"]
        assert "unknown source(s) ['SINCA']" in errors_of(base)

    def test_unknown_where(self, base):
        base["plots"]["serie"]["where"] = "RM"
        assert "unknown entr(y/ies) ['RM']" in errors_of(base)

    def test_v1_names_get_a_hint(self, base):
        base["plots"]["serie"]["time"] = "2018"
        base["plots"]["serie"]["domains"] = ["RM"]
        message = errors_of(base)
        assert (
            "plots.serie.time: Extra inputs are not permitted (in v2: when)" in message
        )
        assert (
            "plots.serie.domains: Extra inputs are not permitted (in v2: where)"
            in message
        )

    def test_matplotlib_keys_go_under_style(self, base):
        base["plots"]["serie"]["figsize"] = [12, 4]
        assert "['figsize'] go to matplotlib, so they belong under style" in errors_of(
            base
        )

    def test_style_keys(self, base):
        base["plots"]["serie"]["style"] = {"figsize": [12, 4], "dpi": 100}
        validate(base)
        base["plots"]["serie"]["style"] = {"linewidht": 2}
        assert "style keys ['linewidht']" in errors_of(base)

    def test_when_formats(self, base):
        for when in (
            "1/1/2015 - 31/12/2019",
            "2015-01-01 .. 2019-12-31",
            "2018",
            ["2018", "2019"],
        ):
            base["plots"]["serie"]["when"] = when
            validate(base)
        base["plots"]["serie"]["when"] = "31/31/2019"
        assert "plots.serie.when" in errors_of(base)

    def test_templates_use_the_v2_tokens(self, base):
        base["plots"]["serie"]["title"] = "{site} — {var} ({when})"
        validate(base)
        base["plots"]["serie"]["title"] = "{domain}"
        assert "unknown token(s) ['domain']" in errors_of(base)

    def test_per_site_needs_stations(self, base):
        base["plots"]["serie"]["compare"] = ["WRF"]
        base["plots"]["serie"]["per"] = ["site"]
        assert "per: site needs a station source" in errors_of(base)

    def test_where_on_sites_needs_stations(self, base):
        base["where"] = {"RM": {"sites": {"region": 13}}}
        base["plots"]["serie"].update(compare=["WRF"], where="RM")
        assert "filters stations, but the plot has no station source" in errors_of(base)

    def test_onto_may_be_a_support_only_source(self, base):
        base["where"] = {"tres": {"sites": ["a", "b"]}}
        base["plots"]["serie"].update(
            compare=["WRF"],
            where="tres",
            per=["site"],
            match={"onto": "DMC", "radius": "10 km"},
        )
        cfg = validate(base)
        assert cfg.plots["serie"].support_source() == "DMC"

    def test_own_support_names_no_support(self, base):
        base["plots"]["serie"]["match"] = {"support": "own"}
        assert validate(base).plots["serie"].match.support == "own"
        base["plots"]["serie"]["match"] = {"support": "own", "onto": "DMC"}
        assert "support: own leaves every source on its own places" in errors_of(base)

    def test_match_fields(self, base):
        base["plots"]["serie"]["match"] = {"radius": "10 s"}
        assert "is not a length" in errors_of(base)
        base["plots"]["serie"]["match"] = {"dt": "soon"}
        assert "is not a time tolerance" in errors_of(base)

    def test_scatter_compares_two(self, base):
        base["plots"]["sc"] = {
            "type": "scatter",
            "compare": ["DMC"],
            "vars": ["Temperatura"],
        }
        assert "exactly two sources" in errors_of(base)

    def test_overlay_is_grid_then_stations(self, base):
        base["plots"]["so"] = {
            "type": "spatial-overlay",
            "sources": ["DMC", "WRF"],
            "vars": ["Temperatura"],
        }
        assert "takes [grid, stations]" in errors_of(base)
        base["plots"]["so"]["sources"] = ["WRF", "DMC"]
        validate(base)

    def test_map_takes_one_source(self, base):
        base["plots"]["m"] = {
            "type": "spatial-map",
            "source": "WRF",
            "vars": ["Temperatura"],
        }
        assert validate(base).plots["m"].plot_sources() == ["WRF"]


class TestVariablesOfPlots:
    def test_plotted_variables_are_in_the_catalog(self, base):
        base["plots"]["serie"]["vars"] = ["Presion"]
        assert "'Presion' is not in variables:" in errors_of(base)

    def test_and_in_every_compared_source(self, base):
        base["plots"]["serie"]["vars"] = ["PM25"]
        assert "'PM25' is not declared in source 'DMC'" in errors_of(base)

    def test_omitted_vars_are_the_shared_catalog_variables(self, base):
        del base["plots"]["serie"]["vars"]
        cfg = validate(base)
        assert cfg.plot_vars(cfg.plots["serie"]) == ["Temperatura"]

    def test_a_unit_override_per_plot(self, base):
        base["plots"]["serie"]["vars"] = {"Temperatura": "K"}
        validate(base)


class TestCustom:
    def layers(self, *layers):
        return {"type": "custom", "vars": ["Temperatura"], "layers": list(layers)}

    def test_layers_name_their_source(self, base):
        base["plots"]["c"] = self.layers(
            {
                "type": "series",
                "source": "DMC",
                "x": "time",
                "style": {"color": "k"},
                "reduce": {"*": "max"},
            },
        )
        layer = validate(base).plots["c"].layers[0]
        assert layer.source == "DMC"
        assert layer.dim_reduce == {"*": "max"}

    def test_v1_layer_keys_are_refused(self, base):
        base["plots"]["c"] = self.layers(
            {"type": "series", "dataset": "DMC", "x": "time"}
        )
        assert "dataset: Extra inputs are not permitted (in v2: source)" in errors_of(
            base
        )

    def test_style_is_explicit(self, base):
        base["plots"]["c"] = self.layers(
            {"type": "series", "source": "DMC", "x": "time", "color": "k"}
        )
        assert "layers.0.color: Extra inputs are not permitted" in errors_of(base)

    def test_subplots_are_layers(self, base):
        base["plots"]["c"] = {
            "type": "custom",
            "vars": ["Temperatura"],
            "subplots": [{"type": "series", "source": "DMC", "x": "time"}],
        }
        assert "subplots: Extra inputs are not permitted (in v2: layers)" in errors_of(
            base
        )

    def test_role_references(self, base):
        base["plots"]["c"] = self.layers(
            {
                "type": "band",
                "lower": "WRF::Temperatura",
                "upper": "DMC::Temperatura",
                "x": "time",
            },
        )
        assert validate(base).plots["c"].plot_sources() == ["DMC", "WRF"]

    def test_decoration_statistic_needs_a_source(self, base):
        plot = self.layers({"type": "series", "source": "DMC", "x": "time"})
        plot["decorations"] = [{"type": "hline", "at": "mean"}]
        base["plots"]["c"] = plot
        assert "needs a 'source'" in errors_of(base)

    def test_match_needs_compare(self, base):
        plot = self.layers({"type": "series", "source": "DMC", "x": "time"})
        plot["match"] = {"radius": 1000}
        base["plots"]["c"] = plot
        assert "match says how compared sources meet" in errors_of(base)


class TestComparisons:
    def test_sources_in_different_units_need_one_in_the_catalog(self, base):
        base["variables"]["Temperatura"] = None
        message = errors_of(base)
        assert (
            "'Temperatura' comes in" in message
            and "give it a unit in variables:" in message
        )

    def test_a_unit_per_plot_also_settles_it(self, base):
        base["variables"]["Temperatura"] = None
        base["plots"]["serie"]["vars"] = {"Temperatura": "K"}
        validate(base)

    def mobile(self, base, **read):
        base["variables"]["Precip"] = {"unit": "mm", "aggregate": "sum"}
        base["sources"]["DMC"]["vars"]["Precip"] = "pp [mm]"
        base["sources"]["MOVIL"] = {
            "reader": "mobile-csv",
            "path": "/m.csv",
            "vars": {"Precip": "pp [mm]"},
            "read": read,
        }
        base["plots"]["lluvia"] = {
            "type": "timeseries",
            "compare": ["MOVIL", "DMC"],
            "vars": ["Precip"],
            "match": {"radius": "20 km"},
        }
        return base

    def test_an_accumulation_against_instants(self, base):
        assert "accumulates, but the rows of ['MOVIL'] are instants" in errors_of(
            self.mobile(base)
        )

    def test_an_accumulation_against_periods(self, base):
        validate(self.mobile(base, start_col="inicio", end_col="fin"))
        assert (
            validate(self.mobile(base, start_col="inicio", end_col="fin"))
            .sources["MOVIL"]
            .form
            == "obs"
        )
