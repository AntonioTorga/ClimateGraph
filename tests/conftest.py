"""Shared fixtures and collection rules for the ClimateGraph test suite.

Tests that need the NetCDF samples in ``test_data/data/`` are marked
``@pytest.mark.slow``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

# ``test_against_manual_filter.py`` is an ad-hoc analysis script that imports
# data from a CR2 NFS share. It is not a real test; ignore it during collection
# so the rest of the suite can run.
collect_ignore = ["test_against_manual_filter.py"]


REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA_DIR = REPO_ROOT / "test_data"


# ---------------------------------------------------------------------------
# Misc fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_output_dir(tmp_path) -> Path:
    """Throwaway directory tests can write outputs into."""
    out = tmp_path / "results"
    out.mkdir()
    return out


@pytest.fixture
def test_data_dir() -> Path:
    """Repo-relative path to ``ClimateGraph/test_data``."""
    return TEST_DATA_DIR


def _is_real_netcdf(p: Path) -> bool:
    try:
        with p.open("rb") as fh:
            sig = fh.read(8)
        # HDF5 magic = \x89HDF\r\n\x1a\n ; classic NetCDF = b"CDF"
        return sig.startswith(b"\x89HDF") or sig.startswith(b"CDF")
    except OSError:
        return False


def pytest_collection_modifyitems(config, items):
    """Auto-skip @slow tests when the sample NetCDFs are not on disk.

    Lets ``pytest`` work on fresh clones (or in CI without the data folder)
    without explicit ``-m "not slow"`` filtering.
    """
    have_samples = (TEST_DATA_DIR / "data").is_dir() and any(
        _is_real_netcdf(p) for p in (TEST_DATA_DIR / "data").glob("*.nc")
    )
    if have_samples:
        return
    skip_slow = pytest.mark.skip(reason="NetCDF samples not present in test_data/data/")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
