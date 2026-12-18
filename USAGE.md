# ClimateGraph — cheat sheet

The verbs, a skeleton and the traps. The full reference is the *Configuration* section of the docs
([climategraph.readthedocs.io](https://climategraph.readthedocs.io/en/latest/configuration/index.html),
source in `docs/source/configuration/`): one page per block, with every key, reader, plot type and layer.

## Run

```bash
ClimateGraph check   config.yaml            # validate; count the figures; reads no data
ClimateGraph check   config.yaml --plan     # also: the steps, what each source reads, what is cached
ClimateGraph run     config.yaml            # compute what the cache lacks, then draw
ClimateGraph process config.yaml            # compute and save every step, draw nothing
ClimateGraph graph   config.yaml            # draw from the cache alone; never reads a source
ClimateGraph run     config.yaml --force    # compute every step again and rewrite the cache
ClimateGraph migrate old.yaml -o new.yaml   # translate a control file of the prototype
ClimateGraph version
```

`--verbose` and `--debug` raise `environment.log` for one run.

## Skeleton

```yaml
extends: comun.yaml              # optional: a file this one builds on

environment:                     # required
  output: ./results/run1         # paths are relative to this file
  cache: ./results/cache         # default: <output>/cache
  workers: 4                     # dask workers; omit to run in one process

variables:                       # each variable once, with its display unit
  Temperatura: degC
  Viento: {unit: m/s, aggregate: max}

sources:                         # required: what data exists
  DMC:
    reader: dmc                  # the reader implies the form (grid, stations, rows)
    path: /data/dmc/*.nc
    vars: {Temperatura: "temperatura [degC]"}
  WRF:
    reader: wrf
    path: /data/wrf/wrfout_d02_{year}-*
    read: {time_offset: -3}      # options of the reader
    vars:
      Temperatura: T2 [K]
      U10: U10                   # a name not in variables: usable in expressions only
      V10: V10
      Viento: = (U10**2 + V10**2)**0.5 [m/s]

where:                           # optional: named selections of places
  prueba: {sites: [330020, 330030, 330019]}

plots:
  defaults:                      # merged under every plot; what a plot writes wins
    compare: [DMC, WRF]
    where: prueba
    when: 2015-01 .. 2019-12
  mensual: {type: timeseries, per: [site], timestep: month}
  ciclo:   {type: timecycle, time_buckets: hour}
```

## Traps

- **YAML retypes values.** Quote a single date (`when: "2021-06-08"`); write a year as a range
  (`2019-01 .. 2019-12`); quote a short variable form inside an inline map (`{T: "T2 [K]"}`).
- **Unknown keys are errors.** Only `style:` goes to matplotlib (figure and savefig options).
- **`plots.defaults` lands on every plot.** Keep there only keys every plot accepts.
- **Top-level keys starting with `.`** are ignored; use them for YAML anchors.
- **Rows have no fixed place.** No `timestep` and no `per: site` on a comparison whose support is rows.
- **Station CSVs are read whole.** A `where` naming stations keeps a run small.
- **No time zones.** Align sources with `read: {time_offset: ...}`.
- **Map colour scale** spans the whole grid, not only what `bbox` shows.

## Where to look

| | |
|---|---|
| What a control file defines | `docs/source/configuration/index.rst` |
| `environment`, `extends` | `docs/source/configuration/environment.rst` |
| `variables` | `docs/source/configuration/variables.rst` |
| `sources`, readers and their options | `docs/source/configuration/sources.rst` |
| `where` | `docs/source/configuration/where.rst` |
| `plots`: types, `compare`/`match`, `when`, `per`, layers | `docs/source/configuration/plots.rst` |
| Accepted datasets and their cost | `docs/source/configuration/datasets.md` |
| Migrating from the prototype | `docs/source/configuration/migrating.rst` |
| One example per plot type | `docs/examples/configs/` |
