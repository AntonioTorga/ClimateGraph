"""Builders for v2 control files, as dicts and on disk."""

from __future__ import annotations

import copy

import pytest

BASE = {
    "environment": {"output": "/tmp/out"},
    "variables": {"Temperatura": "degC", "PM25": {"unit": "ug/m**3"}},
    "sources": {
        "DMC": {
            "reader": "defaultpointsurface",
            "path": "/data/dmc.nc",
            "vars": {"Temperatura": "temperatura [degC]"},
        },
        "WRF": {
            "reader": "wrf",
            "path": "/data/wrf_{year}/wrfout_d02_{year}-*",
            "vars": {"Temperatura": "T2 [K]", "PM25": "PM2_5 [ug/m**3]"},
        },
    },
    "plots": {
        "serie": {
            "type": "timeseries",
            "compare": ["DMC", "WRF"],
            "vars": ["Temperatura"],
        },
    },
}


@pytest.fixture
def base() -> dict:
    """A valid v2 control file as a dict, fresh for each test."""
    return copy.deepcopy(BASE)
