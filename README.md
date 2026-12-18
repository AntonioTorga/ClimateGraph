# 🌍 ClimateGraph

[![CI](https://github.com/AntonioTorga/ClimateGraph/actions/workflows/ci.yml/badge.svg)](https://github.com/AntonioTorga/ClimateGraph/actions/workflows/ci.yml)
[![Documentation](https://readthedocs.org/projects/climategraph/badge/?version=latest)](https://climategraph.readthedocs.io/en/latest/)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**ClimateGraph** reads, transforms and visualizes climate and environmental data
from sources that have nothing in common — a gridded model output, a network of
monitoring stations, a folder of CSVs — and lets you compare them without
writing code for each one.

A single control file says what data exists, how to filter it, and what to draw.

![Hourly PM2.5 from a station network and a model](https://raw.githubusercontent.com/AntonioTorga/ClimateGraph/main/docs/source/_static/examples/timeseries.png)

```yaml
environment:
  output: ./results

variables:
  PM25: ug/m**3

sources:
  STATIONS:
    reader: defaultpointsurface
    path: ./data/stations.nc
    vars: {PM25: "pm25 [ug/m**3]"}
  MODEL:
    reader: defaultgrid
    path: ./data/model.nc
    vars: {PM25: "pm25 [ug/m**3]"}

plots:
  comparison:
    type: timeseries
    compare: [STATIONS, MODEL]
    when: 2021-06-01 .. 2021-06-10
```

```console
$ ClimateGraph run config.yaml
```

That control file draws a figure like the one above. It compares PM2.5 between monitoring stations and a model, and samples the model at the stations so both lines cover the same places and hours.

## Why

- **Grids, stations and mobile measurements together**: `compare` brings every
  source to one support. A grid is sampled at the stations or along a route,
  and the two never need to share a resolution.
- **Config-driven**: the analysis lives in YAML or JSON, not in a script. Every
  key is checked, so a typo is an error that names where it is.
- **Reads only what is asked for**: only the files, stations and variables some
  figure needs are read.
- **Cached**: every step is saved. A second run, or a change in how a figure
  looks, redraws in seconds without opening the data.
- **Extensible**: a new reader or plot primitive is one subclass. It registers
  itself and the configuration schema picks it up.

## Install

Requires Python 3.12+. Some dependencies build against system libraries:

```console
$ sudo apt-get install -y libgeos-dev libproj-dev libhdf5-dev libnetcdf-dev
$ git clone https://github.com/AntonioTorga/ClimateGraph.git
$ cd ClimateGraph
$ pip install -e .
```

The sample NetCDFs under `test_data/data/` are Git LFS and excluded from clones
by default, so this is quick and the fast test suite runs without them.

## Documentation

**[climategraph.readthedocs.io](https://climategraph.readthedocs.io)**

| | |
|---|---|
| [Quickstart](https://climategraph.readthedocs.io/en/latest/getting-started/quickstart.html) | From a blank file to a figure |
| [Examples](https://climategraph.readthedocs.io/en/latest/getting-started/examples.html) | One per plot type, each with the config that produced it |
| [Configuration](https://climategraph.readthedocs.io/en/latest/configuration/index.html) | What a control file defines, then every key of every block |
| [Accepted datasets](https://climategraph.readthedocs.io/en/latest/configuration/datasets.html) | What each reader expects, what data becomes, and what a year of it costs |
| [Architecture](https://climategraph.readthedocs.io/en/latest/architecture/index.html) | How it works, with diagrams, module by module, and how to extend it |
| [API reference](https://climategraph.readthedocs.io/en/latest/api/index.html) | Generated from the source |

Try the examples straight from a clone — the data is in the repository:

```console
$ python docs/examples/make_data.py
$ ClimateGraph run docs/examples/configs/timeseries.yaml
```

A control file written for the first prototype (`analysis:`, `data:`) is translated with
`ClimateGraph migrate old.yaml -o new.yaml`.

## Development

```console
$ pip install -e ".[dev,test,docs]"
$ pre-commit install          # once per clone
$ pytest -m "not slow"
$ make -C docs html
```

Every push and every pull request against `main` or `develop` runs lint, the
fast test suite on Python 3.12 and 3.13, a coverage gate, and a strict
documentation build. Slow tests touch the LFS sample data and skip automatically
when it is absent.

## Funding

This project is funded by ANID (Agencia Nacional de Investigación y Desarrollo)
Chile, through the FONDECYT Regular project N° 1231717, directed by Nicolas
Huneeus.

## License

MIT — see [LICENSE](LICENSE).
