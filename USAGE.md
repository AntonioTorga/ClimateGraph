# ClimateGraph — Usage & Config Reference

The reference for writing ClimateGraph control files. A control file says what data exists (`sources`), which places and periods to look at (`where`, `when`) and what to draw (`plots`). ClimateGraph reads only what the plots ask for, computes each step once, keeps the results in a cache, and draws.

Which files each reader accepts, what they become once read, and what they cost is on the *Accepted datasets* page (`docs/source/reference/datasets.md`).

---

## Run

```bash
pip install -e ".[test]"                    # editable install (dev/test extras)

ClimateGraph check  config.yaml             # validate; count the figures; reads no data
ClimateGraph check  config.yaml --plan      # also: the steps, what each source reads, what is cached
ClimateGraph run    config.yaml             # compute what the cache lacks, then draw
ClimateGraph process config.yaml            # compute and save every step, draw nothing
ClimateGraph graph  config.yaml             # draw from the cache alone; never reads a source
ClimateGraph run    config.yaml --force     # compute every step again and rewrite the cache
ClimateGraph migrate old.yaml -o new.yaml   # translate a v1 control file
ClimateGraph version
```

`environment.log` sets how much the run prints; `--verbose` and `--debug` raise it for one run.

A control file may be YAML or JSON. Every key is checked: an unknown or misspelt key is an error that names where it is (`plots.mensual.timestep`). A key from v1 says what replaced it (`time` → `when`).

Examples, one per plot type, are in `docs/examples/configs/`.

---

## Skeleton

```yaml
extends: comun.yaml          # optional: another control file this one builds on

environment:                 # required: where and how the run goes
  output: ./results/run1

variables:                   # the variables plots may draw, and their units
  Temperatura: degC

sources:                     # required: what data exists and how to read it
  DMC: { ... }
  WRF: { ... }

where:                       # optional: named selections of places
  prueba: { ... }

plots:                       # what to draw
  defaults: { ... }          # optional: merged under every plot
  mensual: { ... }
```

The names (`DMC`, `prueba`, `mensual`) are your own. Plots refer to sources and selections by these names.

A complete file:

```yaml
environment:
  output: /data/figuras/wrf-dmc        # relative paths are relative to this file
  log: info
  workers: 8

variables:
  Temperatura: degC
  VelViento: m/s

sources:
  DMC:
    reader: station-per-file
    path: /data/dmc/{site}.csv
    sites: {table: /data/dmc/stations.csv, key: station, id: name}
    vars:
      Temperatura: temperatura [degC]
      VelViento: fuerzaDelVientoPromedio10Minutos [knot]
  WRF:
    reader: wrf
    path: /data/wrf/HISTORIC_{year}/wrfout_d02_{year}-*
    vars:
      Temperatura: T2 [K]
      U10: U10
      V10: V10
      VelViento: = (U10**2 + V10**2)**0.5 [m/s]

where:
  prueba: {sites: [330020, 330030, 330019]}

plots:
  defaults:
    type: timeseries
    compare: [DMC, WRF]
    where: prueba
    per: [site, var]
    when: 2015-01-01 .. 2019-12-31
    grid: true
    style: {figsize: [12, 4]}
  mensual: {timestep: month, title: DMC vs WRF — monthly means}
  anual: {timestep: year, title: DMC vs WRF — yearly means, style: {figsize: [10, 4]}}
```

---

## `extends` — build on another file

```yaml
extends: wrf-dmc.yaml
environment: {output: salida/2018}
plots:
  defaults: {when: 2018-01-01 .. 2018-12-31}
```

The file named by `extends` is read first and this file is laid over it:

- **Mappings merge**, key by key, at any depth.
- **Lists and scalars replace**: `where: {prueba: {sites: [340031]}}` replaces the parent's list of sites; it does not add to it.
- `plots.defaults` merges with the parent's `defaults`; then it goes under every plot.
- **Paths** are relative to the file that writes them.
- **Cycles** are an error.

A file extends at most one other. Top-level keys that start with `.` are ignored, so they can hold YAML anchors.

---

## `environment` — where and how the run goes

```yaml
environment:
  output: ./results/run1      # required; figures land in output/<plot name>/
  log: info                   # quiet | info | verbose | debug
  workers: 16                 # dask worker processes; omit to run in one process
  cache: ./cache              # default output/cache; false saves nothing
  figure: {format: png, dpi: 200}   # defaults jpg and 400; a plot's style wins
```

---

## `variables` — what each variable means

Every variable a plot draws must be listed here.

```yaml
variables:
  Temperatura: degC                       # the unit it is drawn in
  Precip: {unit: mm, aggregate: sum}      # summed, not averaged, in any time aggregation
  Indice:                                 # empty: drawn in its native unit
```

Every source brings its values to this unit before plotting or comparing. Units are [pint](https://pint.readthedocs.io/) units; `ppb` and `ppm` are defined too. `aggregate` is `mean` (default), `sum`, `min` or `max`. It decides how the variable collapses whenever it is aggregated in time: a `timestep`, or a row's period.

A plot may override the unit with `vars: {Temperatura: K}`.

---

## `sources` — what data exists

```yaml
sources:
  WRF:
    reader: wrf                         # the reader decides the form: grid, points or rows
    path: /data/wrf/wrfout_d02_{year}-* # a glob, a list of globs, or one path
    vars: { ... }                       # the variables to read; omit to keep every one
    reduce: {z: {isel: 0}}              # optional: reduce dimensions at read time
    read: {time_offset: -3}             # optional: reader options
```

### Readers

| Form | Readers |
|---|---|
| grid (`Grid`) | `wrf`, `chimere`, `defaultgrid` |
| fixed stations (`Points`) | `station-per-file`, `single-file`, `variable-per-file`, `defaultpointsurface` (also `dmc`, `sinca`) |
| mobile stations (`Obs`) | `mobile-csv` |

The *Accepted datasets* page describes the files each reader expects.

### `path`

A glob, a list of globs, or one path. Three placeholders take their values from what the plots ask for:

- `{year}`, `{month}`: the years (months) of the `when` of every plot using the source. With no `when`, they act as `*`.
- `{site}`: the stations the plots ask for (needs `sites`). With no station asked for, every station in the table.

Grid readers open only the files whose time span meets some plot's `when`. A requested period with no files gives a warning naming the source and the years.

### `vars`

```yaml
vars:
  Temperatura: T2 [K]                          # file variable T2, in kelvin
  U10: U10                                     # no unit declared: never converted
  VelViento: = (U10**2 + V10**2)**0.5 [m/s]    # computed from other variables of this source
  O3: {name: O3, unit: ppb, reduce: {z: {isel: 0}}}   # long form; reduce for this variable alone
  CO: {name: CO, unit: ppm, operation: "x / 1000"}    # x is the file variable itself
```

- **Short form:** `name [unit]` or `= expression [unit]`. Inside an inline YAML mapping, quote it (`{T: "T2 [K]"}`), because there `[` opens a list.
- **Long form:** `{name, unit, operation, reduce}`.
- **List form:** `vars: [NO2, CO]` keeps those file variables, with their own names and no units.
- **Omitted:** every file variable, with its own name.

An `operation` uses `+ - * / **`, numbers, the source's file variables, and `x` for the variable itself.

### `sites` — the station table

```yaml
sites:
  table: /data/dmc/stations.csv     # CSV, or Excel by suffix
  key: station                      # the column matching the data's station ids (the file names)
  id: name                          # the column naming each station in titles and filenames
```

Required by the CSV station readers. Station ids must be unique within a source.

### `read` — reader options

| Option | Readers | Meaning |
|---|---|---|
| `time_offset` | all | hours added to the time coordinate (`-3`: UTC to Chile in summer) |
| `rename` | all | `{file name: canonical name}` for dimensions and coordinates |
| `chunks`, `open_engine`, `load_mode` | all | how files are opened (dask chunks, xarray engine, `safe`/`unsafe`) |
| `save_to` | all | write what was read to a NetCDF file |
| `time_col` | CSV readers, `mobile-csv` | the column holding the time |
| `var_files` | `variable-per-file` | `{variable: file}`: the file each variable is in |
| `lat_col`, `lon_col` | `mobile-csv` | the columns holding the place |
| `start_col`, `end_col` | `mobile-csv` | the columns holding the period each row covers |

ClimateGraph does not convert time zones. Station files are usually in local time and model output in UTC.

### `points` — named places with no values

```yaml
sources:
  LUGARES:
    points: {table: lugares.csv, name: name, lat: latitude, lon: longitude}
    # points: [{name: Centro, lat: -33.44, lon: -70.65}, ...]
```

A points source reads no files. It is a set of places to sample a grid at: `compare: [WRF]` with `match: {onto: LUGARES}`.

---

## `where` — which places

```yaml
where:
  prueba: {sites: [330020, 330030]}                 # stations, by id or by key
  rm: {sites: {region: 13}}                         # stations, by a column of the table
  santiago: {polygon: [[-70.9, -33.3], [-70.4, -33.3], [-70.4, -33.7], [-70.9, -33.7]]}
  comunas: {shapefile: {path: comunas.shp, field: NOM_COM, value: [Santiago, Maipú]}}
  en-wrf: {clip_to: WRF}                            # inside the footprint of a grid source
```

Each key is a constraint. An entry with several keys keeps what meets all of them.

- `sites` acts on the stations of the plot. With several networks, it acts on each with its own table. A column one network's table lacks is an error naming that table.
- Stations and rows outside the selection are dropped. A grid is masked: its cells keep their places.
- A selection never changes where sources meet: that is `compare`'s job.

A plot uses a selection with `where: prueba`. A list (`where: [rm, santiago]`) opens one figure per selection.

---

## `plots` — what to draw

### Fields every plot takes

| Field | Meaning |
|---|---|
| `type` | the plot type, below |
| `vars` | `[list]`, or `{var: unit}` to override the unit. Omitted: the catalog variables every source of the plot has. More than one opens one figure per variable. |
| `where` | a selection, or a list of them (one figure each) |
| `when` | a period, or a list of them (one figure each); syntax below |
| `per` | axes that open figures even with one value: `site`, `var`, `where`, `when` |
| `reduce` | how the dimensions a figure does not draw collapse; see below |
| `title`, `filename` | templates; see *Names* below |
| `xlabel`, `ylabel`, `colorbar_label` | axis and colour-bar labels |
| `grid` | reference lines: `true`, `12`, or `{x: 12, y: ticks, offset: 0.5}` |
| `xticks`, `yticks` | named ticks: `{0: Surface, 5: 850 hPa}` |
| `style` | what goes to matplotlib: `figsize`, `dpi`, `format`, `layout`, `facecolor`, `transparent`, `bbox_inches`, … |

Only `style` reaches matplotlib. A matplotlib key written at plot level is an error that points to `style:`.

### `plots.defaults`

```yaml
plots:
  defaults:
    type: timeseries
    compare: [DMC, WRF]
    when: 2015 .. 2019
  mensual: {timestep: month}
  anual: {timestep: year}
```

`defaults` is merged under every plot, the plot's own keys winning. Every key in it must be valid for every plot it lands on: a `compare` in `defaults` breaks a `spatial-map` in the same file.

### Plot types

```yaml
plots:
  # One line per source over time.
  serie:
    type: timeseries                 # aliases: ts, time-series
    compare: [DMC, WRF]
    match: {radius: 10 km}           # optional; see compare and match
    timestep: month                  # optional time aggregation

  # Value against value: compare[0] on x, compare[1] on y.
  disp:
    type: scatter                    # alias: sc
    compare: [DMC, WRF]              # exactly two
    timestep: day

  # Mean cycle; the first source gets the ± 1 standard deviation band.
  ciclo:
    type: timecycle                  # aliases: cycle, time cycle
    compare: [SINCA, CHIMERE]
    time_buckets: hour               # minute | hour | day | dayofyear | weekday | week | month | quarter | season

  # One source on a map: a grid as filled contours, stations or rows as points.
  mapa:
    type: spatial-map                # aliases: map, sm, spatialmap
    source: CHIMERE
    cmap: YlOrBr
    levels: 12

  # A grid with stations drawn over it.
  overlay:
    type: spatial-overlay            # aliases: so, spatialoverlay
    sources: [CHIMERE, SINCA]        # [grid, stations]
    drop_nans: true
```

`timestep` takes `minute`, `hour`, `day`, `week`, `month`, `quarter`, `year`, and `month_end`, `quarter_end`, `year_end`; also `daily`, `monthly`, `annual`, … and pandas frequencies (`MS`, `h`). The plain forms label each bucket with its start, the `_end` forms with its end. `season`, `weekday` and `dayofyear` are calendar buckets, for `time_buckets` only.

Map fields, on both map types:

| Field | Default | Meaning |
|---|---|---|
| `levels` | 10 | number of colour levels |
| `cmap` | `viridis` | matplotlib colour map |
| `bbox` | from the data | `[lon_min, lat_min, lon_max, lat_max]` |
| `padding` | 0.05 | margin around the automatic extent, as a fraction of each span |
| `crs` | `platecarree` | map projection |
| `coastlines`, `borders` | `true` | drawn or not |
| `drop_nans` | `false` | leave out stations with no value |
| `markersize` | 40 | point size (`spatial-map` only) |

### `type: custom` — layers on shared axes

A custom plot is described layer by layer. Each layer is a primitive drawn onto the same axes. You choose which coordinate goes on `x` and `y`.

```yaml
plots:
  compuesto:
    type: custom
    when: 2021-06-01 .. 2021-06-07
    vars: [PM25]                      # every layer draws PM25 (one figure per variable)
    grid: true
    layers:
      - {type: series, source: STATIONS, x: time, label: Observations, style: {color: black}}
      - {type: series, source: MODEL, x: time, label: Model, style: {color: tab:red}}
    decorations:
      - {type: hline, at: 50, label: daily norm, style: {color: tab:red, linestyle: "--"}}

  dos-niveles:                        # each layer names its own variable
    type: custom
    layers:
      - {type: series, source: MODEL, var: Temperatura, x: time, reduce: {z: {isel: 0}}, label: surface}
      - {type: series, source: MODEL, var: Temperatura, x: time, reduce: {z: {isel: 2}}, label: level 2}
```

Fields every layer takes: `type`, `source`, `var` (or `SOURCE::VAR`), `x`, `y`, `when`, `reduce`, `unit`, `label`, `style`. `when` on a layer is a period for that layer alone, winning over the plot's, so two windows can share one figure. `x` and `y` name a coordinate, which may be 2-D (`longitude` on `(y, x)`). Everything not on an axis is collapsed with `reduce`'s `"*"` entry, `mean` by default.

| Primitive | Needs | Own fields |
|---|---|---|
| `series` (`line`) | `x` | — |
| `band` (`fill_between`) | `x` | `spread: std` or `minmax` (with `k`), or `lower`/`upper`; `alpha` |
| `contourf` | `x`, `y` | `levels`, `cmap` |
| `contour` | `x`, `y` | `levels`, `colors`, `linewidths`, `clabel` |
| `raster` (`pcolormesh`) | `x`, `y` | `cmap`, `vmin`, `vmax` |
| `points` (`scatter`) | `x`, `y` | `markersize`, `cmap`, `edgecolor`, `drop_nans` |
| `arrows` (`quiver`) | `x`, `y` | `u`/`v` or `speed`/`direction`; `thin`, `normalize`, `scale`, `color`, `pivot` |
| `gradient` | `x`, `y` | `thin`, `normalize`, `descending`, `scale`, `color`, `pivot` |
| `rose` | polar axes | `angle`, `radius`, `angle_bins`, `radius_bins`, `levels`, `statistic`, `min_count`, `cmap` |

Decorations are drawn after every layer: `hline` (`threshold`) and `vline` (`marker`). `at` is a number, a date, a statistic of the data (`mean`, `median`, `min`, `max`, `p10` … `p99`, `argmax`, `argmin`) or a list of them, one line each. A statistic needs a `source`.

Plot-level fields of `custom`: `compare` and `match` (as below), `timestep`, `projection: rectilinear | polar`, and `angular` (`cycle`, `period`, `zero`, `direction`) for polar axes.

Examples of every primitive and decoration are in `docs/examples/configs/`.

---

## `compare` and `match` — putting sources on one support

`compare` lists the sources drawn together. ClimateGraph brings them to a **common support** before drawing, so every source has a value at the same places and times:

| Sources in the plot | Support |
|---|---|
| a grid and a station network | the network's stations; the grid is sampled at them |
| a grid and several networks | the union of their stations; the grid is sampled at all of them, and each network has values only at its own |
| networks only | the union, unpaired; `match: {onto: DMC, radius: 5 km}` pairs the others to DMC's nearest station |
| two grids | the coarser grid; the finer is averaged onto it (same resolution: the first in `compare`) |
| a grid or a network, and rows (`Obs`) | the rows |

```yaml
match:
  radius: 10 km          # how far a place may be from the nearest source place; default 1.5 grid cells
  method: nearest        # or gaussian (grid sources)
  dt: 30min              # time tolerance against rows; default half the source's step
  onto: DMC              # the source whose places are the support; it need not be drawn
  cosample: true         # blank a sampled source where the support has no value
  support: common        # own: each source over its own places, no common support
```

**Co-sampling is the default.** A sampled source is blanked wherever the support has no value. A figure whose observations are all empty is skipped, with a message.

`support: own` draws each source over its own places: the whole network against the whole grid. The figure is marked as not co-sampled.

`compare: [CHIMERE]` with `match: {onto: DMC}` samples CHIMERE at DMC's stations without drawing DMC.

With `per: site` and several networks, the figures open per network and station, and the title names the network.

---

## Fan-out — how many figures

Every axis with more than one value opens one figure per value:

- several `vars`;
- a list in `when`;
- a list in `where`.

`per` adds axes that open figures even with one value. It is mostly used for `site`: one figure per station of the support, without listing them. The axes multiply.

`ClimateGraph check` prints the number of figures each plot writes.

---

## Names — titles and filenames

```yaml
filename: pm25                      # plain stem
filename: "{var}/{site}"            # template; subfolders are created
title: "PM2.5 in {site} — {when}"
```

Tokens: `{site}`, `{var}`, `{where}`, `{when}`, `{source}`. A token the plot cannot supply is a config error.

A plain stem is kept as written, **plus** every axis the figures fan out over that it does not already name. Without that, two figures would write to one path. With no fan-out you get exactly what you wrote. The title follows the same rule, so a fan-out never repeats a title. A station is named by the table's `id` column. In filenames, names are made path-safe (accents folded, spaces to dashes): `Peñalolén` is written `Penalolen`.

Figures go to `output/<plot name>/`.

---

## `when` — periods

```yaml
when: 2015-01-01 .. 2019-12-31        # ISO, with " .. "
when: 2018-01 .. 2018-08              # each end covers its resolution: January to the end of August
when: "2021-06-08"                    # one day — quoted, see below
when: 1/1/2015 - 31/12/2019           # day first, "-" or "to"
when: 6/2021                          # all of June 2021
when: [2018-01, 2018-02, 2018-03]     # one figure per period
```

A coarse end covers its whole resolution: `2018` is all of 2018, `2018-08` all of August.

**Quote a single ISO date.** YAML reads `2021-06-08` as a date, not as text, and v2 then refuses it. Ranges (`2021-06-01 .. 2021-06-10`) and months (`2018-07`) are text and need no quotes.

---

## `reduce` — collapsing dimensions

```yaml
reduce:
  z: {isel: 0}          # select by index
  z: {sel: 850}         # select by label
  member: mean          # mean | min | max | sum
  "*": max              # how every dimension not drawn collapses (default mean)
```

At a source (`sources.X.reduce`, or inside one variable), `reduce` runs at read time and may not hold `"*"`. On a plot it collapses what the figure does not draw. On a `custom` layer or decoration, its entries win over the plot's, `"*"` included.

---

## The cache

Every small result is saved in `environment.cache` (default `output/cache`): station and row data after each step, and grid layers once reduced to what the figure draws. A lazy grid with time is never saved.

- Files are named after the step, sources, selection and period, plus four characters of a key: `cmp_DMC+WRF_prueba_2015-2019_3f9a.nc`.
- A saved step is valid while the configuration of its chain is the same and the files of its sources have the same names, sizes and modification times. Nothing else is re-read to check.
- A valid step skips everything before it. The second run of the same file opens no source.
- Changing only how figures look costs seconds. Changing a step recomputes from that step on, and the log says what changed.

`ClimateGraph check --plan` marks each step as cached or to compute. `graph` fails, naming what is missing, if a step is not saved.

---

## Migrating from v1

```bash
ClimateGraph migrate old.yaml -o new.yaml     # --cwd DIR if old.yaml ran from another folder
```

`migrate` writes the v2 file (it never overwrites one) and lists, as warnings, everything it changed in meaning or dropped. What cannot be translated is listed, and the command fails. Every other verb takes v2 only: a v1 file fails with a message pointing to `migrate`.

| v1 | v2 |
|---|---|
| `analysis: {output_path, workers, debug}` | `environment: {output, workers, log}` |
| `data:` | `sources:` |
| `topology:` | nothing: the reader implies it |
| `metadata`, `station_key`, `station_name` | `sites: {table, key, id}` |
| a list of station files | `path: .../{site}.csv` and a `where` |
| `vars` of each plot | `variables:`, once; a plot with another unit keeps a `vars` override |
| `domains:` (`attr`, `polygon`, `shapefile`) | `where:` |
| `resample_to`, `radius_of_influence` | `compare` and `match: {radius}` |
| `one_for_each: true` | `per: [site]` |
| `time:` | `when:` |
| `dim_reduce:` | `reduce:` |
| `data:` on a map; `base`/`superposed` | `source:`; `sources: [grid, stations]` |
| `subplots:`, `dataset:` | `layers:`, `source:` |
| matplotlib keys at plot level | `style:` |
| `reduction_method` | dropped (it was always `mean`) |

A v1 comparison without `resample_to` averaged each source over its own places. It is translated as `match: {support: own}`.

---

## Gotchas

- **Quote single ISO dates** in `when`: `when: "2021-06-08"`.
- **`style` takes figure and savefig options only.** Everything else on a plot is a field of ClimateGraph.
- **`plots.defaults` lands on every plot.** Keep there only keys that every plot in the file accepts.
- **Rows have no fixed place.** A `timestep` on a comparison whose support is rows fails when the plot runs. `per: site` does not apply to rows.
- **Station CSVs are read whole.** Every file opened is read entirely, all years and columns; a `where` naming stations is what keeps a run small.
- **No time-zone conversion.** Align sources with `read: {time_offset: ...}`.
- **Map colour scale.** It spans the values of every layer, the whole grid included, not only what `bbox` shows.
