"""The disk cache: a second run reads nothing, and a change says what changed."""

import logging
import os

import numpy as np
import pytest

from ClimateGraph.data.source import Source
from ClimateGraph.products import assemble, build, execute
from ClimateGraph.products.cache import Cache, CacheMiss, compact_when

SERIE = {
    "type": "timeseries",
    "compare": ["DMC", "MODEL"],
    "per": ["site"],
    "when": "2018-01 .. 2018-03",
    "vars": ["Temperatura"],
}
PLOTS = {
    "mensual": {**SERIE, "timestep": "month"},
    "mapa": {
        "type": "spatial-map",
        "source": "MODEL",
        "when": "2018-01-01",
        "vars": ["Temperatura"],
    },
}


@pytest.fixture
def reads(monkeypatch):
    """The sources read, in order."""
    names = []
    ingest = Source.ingest

    def counted(self, *args, **kwargs):
        names.append(self.name)
        return ingest(self, *args, **kwargs)

    monkeypatch.setattr(Source, "ingest", counted)
    return names


def run_cached(cfg, **options):
    plan = build(cfg)
    return assemble(plan, execute(plan, Cache.of(plan), **options))


def values(figures) -> np.ndarray:
    return np.concatenate(
        [
            np.ravel(layer.data[role].values)
            for figure in figures
            for layer in figure.layers
            for role in layer.data
        ]
    )


def test_a_second_run_reads_no_source(project, reads):
    cfg = project(PLOTS)
    first = run_cached(cfg)
    assert sorted(reads) == ["DMC", "MODEL"]
    reads.clear()
    second = run_cached(cfg)
    assert reads == []
    np.testing.assert_array_equal(values(first), values(second))
    assert [f.slot for f in first] == [f.slot for f in second]


def test_files_are_named_after_what_they_hold(project, tmp_path):
    run_cached(project(PLOTS))
    names = sorted(p.name[:-8] for p in (tmp_path / "out" / "cache").glob("*.nc"))
    assert "cmp_DMC+MODEL_201801-201803" in names
    assert "agg-month_MODEL_201801-201803" in names
    assert "red_MODEL_Temperatura_20180101" in names
    # A grid with time is never saved: it would copy the source.
    assert not any(name.startswith("sel_MODEL") for name in names)


def test_a_changed_parameter_recomputes_from_its_step(project, reads, caplog):
    run_cached(project(PLOTS))
    reads.clear()
    changed = {**PLOTS, "mensual": {**PLOTS["mensual"], "match": {"radius": "20 km"}}}
    with caplog.at_level(logging.INFO):
        run_cached(project(changed))
    # The stations' prepared values still hold; the model is sampled again.
    assert reads == ["MODEL"]
    assert "match.radius: null → 20 km" in caplog.text


def test_a_changed_file_recomputes_and_names_it(project, reads, caplog, tmp_path):
    cfg = project(PLOTS)
    run_cached(cfg)
    reads.clear()
    table = tmp_path / "dmc" / "330020.csv"
    stat = table.stat()
    os.utime(table, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10**9))
    with caplog.at_level(logging.INFO):
        run_cached(cfg)
    assert "DMC" in reads
    assert "DMC: 1 file(s) changed (e.g. 330020.csv)" in caplog.text


def test_force_computes_everything_again(project, reads):
    cfg = project(PLOTS)
    run_cached(cfg)
    reads.clear()
    run_cached(cfg, force=True)
    assert sorted(reads) == ["DMC", "MODEL"]


def test_drawing_from_the_cache_alone(project, reads):
    cfg = project(PLOTS)
    with pytest.raises(CacheMiss, match="cmp_DMC\\+MODEL_201801-201803"):
        run_cached(cfg, only_cache=True)
    assert reads == []
    run_cached(cfg)
    reads.clear()
    assert run_cached(cfg, only_cache=True)
    assert reads == []


def test_a_loaded_result_keeps_its_units_and_history(project):
    cfg = project(PLOTS)
    plan = build(cfg)
    computed = execute(plan, Cache.of(plan))
    loaded = execute(plan, Cache.of(plan))
    key = next(k for k in computed if plan.graph.nodes[k].op == "aggregate")
    assert loaded[key].unit("Temperatura") == computed[key].unit("Temperatura")
    assert loaded[key].history == computed[key].history
    assert loaded[key].kind == computed[key].kind == "points"


def test_where_the_cache_goes(project, tmp_path):
    assert project(PLOTS).environment.cache_dir() == tmp_path / "out" / "cache"
    own = project(PLOTS, environment={"output": "out", "cache": "guardado"})
    assert own.environment.cache_dir() == tmp_path / "guardado"
    off = project(PLOTS, environment={"output": "out", "cache": False})
    assert Cache.of(build(off)) is None
    run_cached(off)
    assert not (tmp_path / "out" / "cache").exists()


@pytest.mark.parametrize(
    ("period", "short"),
    [
        ("2015-01-01 .. 2019-12-31", "2015-2019"),
        ("2018", "2018"),
        ("2018-01 .. 2018-08", "201801-201808"),
        ("2018-01", "201801"),
        ("1/6/2021 - 14/6/2021", "20210601-20210614"),
        ("8/6/2021", "20210608"),
        ("2021-06-01 08:00 .. 2021-06-01 10:00", "20210601T0800-20210601T1000"),
    ],
)
def test_periods_are_named_short(period, short):
    assert compact_when(period) == short
