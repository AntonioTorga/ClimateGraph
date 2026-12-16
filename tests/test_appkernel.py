import logging
import subprocess
import sys
import textwrap
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml

from ClimateGraph.appkernel import AppKernel

MODEL = Path(__file__).resolve().parents[1] / "docs" / "examples" / "data" / "model.nc"


@pytest.fixture
def tiny(tmp_path):
    """Write a one-figure control file at a given log level; returns its path."""

    def write(log: str = "info") -> Path:
        config = {
            "environment": {"output": "out", "log": log, "cache": False},
            "variables": {"pm25": None},
            "sources": {"M": {"reader": "defaultgrid", "path": str(MODEL)}},
            "plots": {"mapa": {"type": "map", "source": "M"}},
        }
        path = tmp_path / "config.yaml"
        path.write_text(yaml.safe_dump(config))
        return path

    return write


class TestRun:
    def test_promotes_the_environment(self, tiny, tmp_path):
        kernel = AppKernel()
        kernel.run(tiny(), mode="process")
        assert kernel.output_path == tmp_path / "out"
        assert kernel.workers is None

    def test_draws_every_figure(self, tiny, tmp_path):
        AppKernel().run(tiny())
        assert len(list((tmp_path / "out" / "mapa").glob("*.jpg"))) == 1

    def test_reports_the_plan_before_reading(self, tiny, capsys):
        AppKernel().run(tiny(), mode="process")
        out = capsys.readouterr().out
        assert out.index("Run summary") < out.index("Data ready")


class TestOverrides:
    @pytest.mark.parametrize(
        "log, flag, expected",
        [("info", True, True), ("debug", False, True), ("info", False, False)],
    )
    def test_debug_flag_is_ored_with_the_file(self, tiny, log, flag, expected):
        kernel = AppKernel()
        kernel.run(tiny(log), debug_override=flag, mode="process")
        assert kernel.debug is expected

    @pytest.mark.parametrize(
        "log, flag, expected",
        [("info", True, True), ("verbose", False, True), ("info", False, False)],
    )
    def test_verbose_flag_is_ored_with_the_file(self, tiny, log, flag, expected):
        kernel = AppKernel()
        kernel.run(tiny(log), verbose_override=flag, mode="process")
        assert kernel.verbose is expected


class TestConfigureLogging:
    def test_debug_true_raises_only_climategraph_logger(self):
        kernel = AppKernel()
        kernel.debug = True
        kernel._configure_logging()
        # Debug is scoped to the ClimateGraph package logger; root stays INFO so
        # third-party libraries (matplotlib, PIL) don't spray DEBUG.
        assert logging.getLogger("ClimateGraph").level == logging.DEBUG
        assert logging.getLogger().level == logging.INFO

    def test_debug_false_sets_info_level(self):
        kernel = AppKernel()
        kernel.debug = False
        kernel._configure_logging()
        assert logging.getLogger("ClimateGraph").level == logging.INFO
        assert logging.getLogger().level == logging.INFO


class TestLogStreams:
    """Routine output belongs on stdout.

    A scheduler splitting the streams (``-o out.log -e err.log``) used to get
    an empty out.log and an err.log full of INFO, so a clean run read as a
    failure.
    """

    SCRIPT = textwrap.dedent("""
        import logging
        from ClimateGraph.appkernel import AppKernel
        kernel = AppKernel()
        kernel.debug, kernel.verbose = {debug}, {verbose}
        kernel._configure_logging()
        log = logging.getLogger("ClimateGraph.probe")
        log.debug("D"); log.info("I"); log.warning("W"); log.error("E")
    """)

    def _streams(self, debug: bool, verbose: bool) -> tuple[list[str], list[str]]:
        """Run a probe in a subprocess, since basicConfig is process-global."""
        result = subprocess.run(
            [sys.executable, "-c", self.SCRIPT.format(debug=debug, verbose=verbose)],
            capture_output=True,
            text=True,
            check=True,
        )
        messages = lambda text: [  # noqa: E731
            line.split()[-1] for line in text.strip().splitlines() if line
        ]
        return messages(result.stdout), messages(result.stderr)

    def test_normal_puts_progress_on_stdout_and_problems_on_stderr(self):
        out, err = self._streams(debug=False, verbose=False)
        assert out == ["I"]
        assert err == ["W", "E"]

    def test_verbose_adds_detail_and_keeps_the_split(self):
        out, err = self._streams(debug=False, verbose=True)
        assert out == ["D", "I"]
        assert err == ["W", "E"]

    def test_debug_puts_everything_on_stdout(self):
        # One stream so a trace reads in order.
        out, err = self._streams(debug=True, verbose=False)
        assert out == ["D", "I", "W", "E"]
        assert err == []


class TestDaskClient:
    """``workers`` must buy worker processes, not threads.

    libnetcdf is not thread-safe, so xarray serialises reads behind a lock held
    per process. Threads queue on it and measure slower than no cluster at all;
    processes each hold their own and read in parallel.
    """

    @pytest.fixture
    def captured_cluster(self, monkeypatch):
        captured = {}

        class _FakeCluster:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def close(self):
                pass

        import dask.distributed

        monkeypatch.setattr(dask.distributed, "LocalCluster", _FakeCluster)
        monkeypatch.setattr(dask.distributed, "Client", lambda cluster: MagicMock())
        return captured

    def test_workers_become_processes(self, captured_cluster):
        kernel = AppKernel()
        kernel.workers = 8
        with kernel._dask_client() as client:
            assert client is not None
        assert captured_cluster["n_workers"] == 8
        assert captured_cluster["threads_per_worker"] == 1

    def test_no_workers_means_no_cluster(self, captured_cluster):
        kernel = AppKernel()
        kernel.workers = None
        with kernel._dask_client() as client:
            assert client is None
        assert captured_cluster == {}
