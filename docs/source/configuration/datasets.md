# Accepted datasets

ClimateGraph reads three kinds of data:

- **model output** on a grid, such as WRF and CHIMERE;
- **fixed monitoring stations**, such as the DMC and SINCA networks;
- **mobile stations**: any measurement whose place changes from one row to the next.

Reanalysis, emission inventories and satellite swaths are not accepted yet.

This page describes, for each kind, the files each reader expects, what the data becomes once read, and what reading and processing a year of it costs.

## How data is represented

A source's `reader` decides the shape its data takes. Every source becomes one of three **forms**:

| Form | What it holds | Dimensions | Coordinates | Readers |
|---|---|---|---|---|
| `Grid` | a field on cells | `(time, [z], y, x)` | `latitude`, `longitude` on `(y, x)` | `wrf`, `chimere`, `defaultgrid` |
| `Points` | fixed places | `(time, site)` | `latitude`, `longitude`, `network` and the station table's columns, on `site` | `station-per-file`, `single-file`, `variable-per-file`, `defaultpointsurface` (`dmc`, `sinca`) |
| `Obs` | rows, each with its own place and time | `(obs)` | `time`, `latitude`, `longitude` on `obs`; optionally `time_bnds` on `(obs, bnds)` | `mobile-csv` |

Every form keeps:

- each variable's unit in its `units` attribute, so units survive a NetCDF round trip and the cache;
- a `history` of what was done to it.

Variables are renamed to the names in the source's `vars`. A variable written as `= expression` is computed when the source is read.

A `Grid` is never unfolded into rows: a decade of a regional model is around 10¹¹ of them. When a grid meets stations or rows, the grid is **sampled** at their places. The result has the size of the stations or rows, not of the grid.

## Model output — `Grid`

### Readers

| Reader | Files | How the time span of each file is found | Renamed to the common layout |
|---|---|---|---|
| `wrf` | `wrfout_<domain>_<YYYY-MM-DD_HH:MM:SS>` | from the file name; a file ends where the next one starts | `XLAT`/`XLONG` → `latitude`/`longitude`, `south_north`/`west_east` → `y`/`x`, `bottom_top` → `z`, `Time` or `XTIME` → `time` |
| `chimere` | `chim_<run>_<YYYYMMDDHH>_<hours>_<suffix>.nc` | from the file name: start hour and number of hours | `nav_lat`/`nav_lon` → `latitude`/`longitude`, `time_counter` → `time`, `bottom_top` → `z` |
| `defaultgrid` | CF NetCDF with `time`, `latitude`, `longitude` | from each file's CF time variable, read alone | whatever `read: {rename: {...}}` maps |

Files whose span falls outside every plot's `when` are not opened. A period that has no files gives a warning naming the source and the missing years, and the run goes on.

`{year}` and `{month}` in a path take the years (months) of the plots' `when`, so only those folders are listed.

CHIMERE writes `time_counter` at the centre of each hour (`00:30`, `01:30`, …).

```yaml
sources:
  WRF:
    reader: wrf
    path: /data/WRF/HISTORIC_{year}/wrfout_d02_{year}-*
    vars:
      Temperatura: T2 [K]
      U10: U10
      V10: V10
      VelViento: = (U10**2 + V10**2)**0.5 [m/s]

  CHIMERE:
    reader: chimere
    path: /data/CHIMERE/FDCYT{year}_09KM/*_{year}{month}*_fdcyt.nc   # model output only
    reduce: {z: {isel: 0}}                                           # surface level, at read time
    vars:
      PM25: PM25 [ug/m**3]
      Temperatura: tem2 [K]
```

`reduce` at the source applies to every variable; inside one variable's long form (`{name, unit, reduce}`) it applies to that variable alone.

A CHIMERE run folder also holds emissions (`_aem`, `_bem`, `_fem`, `_sem`), deposition (`_dep`) and restart files (`_start`, `end.*`). The path should match the output files only (`*_fdcyt.nc` above).

### What the files are like

Measured on the 2018 runs, d02 of WRF and the 9 km CHIMERE domain:

| | WRF d02 | CHIMERE 9 km |
|---|---|---|
| Files per year | 365 (one per day, 24 hours each) | 365 (one per day, 24 hours each) |
| Size per year | 321 GB (0.88 GB per file) | 1014 GB (2.78 GB per file) |
| Variables per file | 255 | 77 |
| Grid | 165 × 111 cells, 49 levels | 165 × 111 cells, 30 levels |
| Storage of a 3-D variable | — | uncompressed, one chunk per hour holding all 30 levels |

Because one chunk holds every level, reading the CHIMERE surface still reads the 30 levels from disk. `reduce: {z: {isel: 0}}` cuts the memory held, not the bytes read.

### What it costs

One year (2018) of one variable, 2 m temperature. All the measurements on this page share the machine and method described in [How the numbers were measured](#how-the-numbers-were-measured).

| | WRF d02 | CHIMERE 9 km |
|---|---|---|
| Daily series at 3 stations: first run / repeat | 32 s / 15 s | 17 s / 12 s |
| Annual-mean map of the whole grid: first run / repeat | 13 s / 12 s | 9 s / 10 s |
| Saved in the cache: series / map | 2.0 MB / 260 KB | 2.0 MB / 264 KB |
| Second run, everything from the cache | 4.5 s | 4.5 s |
| Peak memory | 4.5 GB | 4.6 GB |

The first read of a CHIMERE 3-D variable (PM2.5, surface level) took 22 s for the year. The first read of its 2-D precipitation took 29 s.

Cost follows the number of files opened more than the bytes read. The cache holds results reduced to what the figures draw, so a rerun costs seconds and never opens the model files.

## Fixed monitoring stations — `Points`

### Readers

| Reader | Layout | Time column | Station key (default) | Written for |
|---|---|---|---|---|
| `station-per-file` | one CSV per station, named after its key; one column per variable | `timestamp` | `station_id` | DMC, SINCA |
| `single-file` | one CSV holding every station, keyed by a column | `local_date` (time-zone aware, kept as local wall-clock) | `code` | São Paulo (CETESB/QUALAR) |
| `variable-per-file` | one CSV per variable, one column per station | `Fecha`, format `%d-%b-%Y %H:%M:%S` | `Estación` | Quito (REMMAQ) |
| `defaultpointsurface` (`dmc`, `sinca`) | NetCDF on `(time, site)` with latitude and longitude per site | `time` | — | NetCDF exports of DMC and SINCA |

The CSV readers need a station table:

```yaml
sources:
  SINCA:
    reader: station-per-file
    path: /data/sinca/{site}.csv          # only the stations the plots ask for are opened
    sites:
      table: /data/sinca/stations.csv     # CSV, or Excel by suffix
      key: station                        # the column matching the file names
      id: name                            # the column naming each station in titles and filenames
    vars:
      PM25: PM25 [ug/m**3]
    read:
      time_col: timestamp                 # when the file's time column has another name
```

`variable-per-file` also takes `read: {var_files: {PM25: PM25.csv, ...}}`, the file each variable is read from.

A `where` picks stations by `key` or by `id` (`sites: [190, 273]`), or by any column of the table (`sites: {region: M}`). Each station in the result carries the table's columns as coordinates, and `network` names the source it came from.

### Time

Station files are usually written in local time and model output in UTC. ClimateGraph does not convert time zones. `read: {time_offset: <hours>}` shifts a source's times by a fixed number of hours. A fixed offset cannot follow daylight saving time: Chile alternates between UTC−3 and UTC−4.

In 2018 data, hourly PM2.5 at three SINCA stations in Santiago correlated best with CHIMERE shifted by 2 to 4 hours.

### What the files are like

| | DMC | SINCA |
|---|---|---|
| Files | 149, one per station | 137, one per station |
| Size | 3.95 GB (26.5 MB per file on average) | 0.47 GB (3.4 MB per file) |
| One station | Quinta Normal: 361 000 rows, 2016–2026, every 15 min, 19 columns | Pudahuel: 146 000 rows, 2010–2026, hourly, 16 columns |

### What it costs

| | DMC | SINCA |
|---|---|---|
| Daily series at 3 stations, one year | 6 s | 5.5 s |
| Annual-mean map of the whole network | 108 s, 62 GB peak memory | 17 s, 9 GB peak memory |
| Saved in the cache: 3 stations / whole network | 1.7 MB / 31 MB | 0.4 MB / 1.7 MB |
| Second run, everything from the cache | 4.5 s | 4.5 s |

The CSV readers have no time index. Every file opened is read whole, all years and all columns, and `when` is applied afterwards. Cost grows with the number of stations and the length of their files, not with the period asked for. A `where` that names stations is the lever: only their files are opened.

## Mobile stations — `Obs`

### Reader

`mobile-csv` reads CSVs with one row per measurement: a time, a latitude, a longitude and the measured values. Files are stacked row-wise and sorted by time.

```yaml
sources:
  RUTA:
    reader: mobile-csv
    path: /data/ruta/*.csv
    vars:
      PM25: pm25 [ug/m**3]
    read:
      time_col: fecha                     # default: time
      lat_col: lat                        # default: found among the usual names (latitude, lat, …)
      lon_col: lon
      # start_col: inicio                 # a row that covers a period: give both columns;
      # end_col: fin                      #   time becomes its middle and the period is kept as time_bnds
```

A row stands for an instant unless `start_col` and `end_col` give the period it covers, such as an accumulation or a 30-minute mean.

### The support of a comparison with rows

In a `compare` that includes rows, **the rows are the support**. Every other source is brought to the rows' places and times; the rows themselves are never moved.

| Source compared with the rows | In space | In time |
|---|---|---|
| a grid | the nearest cell within `match.radius` (by default 1.5 cells); `method: gaussian` weighs the 8 nearest | the grid time nearest the row, within `match.dt` (by default half the grid's step); for a row with a period, the grid values inside it, collapsed with the variable's `aggregate` |
| a station network | the stations within `match.radius` (required; at most the 16 nearest), averaged | the station values within ±`match.dt` (by default half the stations' step), or inside the row's period, collapsed with the variable's `aggregate` |
| other rows | not supported yet | |

With `cosample` (the default), the sampled source is blanked where the row has no value.

When stations are compared with rows, a variable with `aggregate: sum` needs rows with periods. Summing over a ±`dt` window would make the total depend on `dt`, so it is a validation error.

Comparisons with rows work in `timeseries` and `scatter`. A `spatial-map` of a mobile source draws its rows as points.

Rows have no fixed place, so these do not apply to them:
- `timestep`: aggregating rows in time needs a fixed place. It fails when the plot runs, not at `check`.
- `per: site`.

### What it costs

A synthetic route through Santiago, one row per minute:

| | 1 month (44 640 rows) against CHIMERE | 1 month against SINCA | 1 year (525 600 rows) against CHIMERE |
|---|---|---|---|
| First run | 5.5 s | 15.6 s | 14 s |
| Of which reading and sampling | 2.5 s | 12.8 s | 7.3 s |
| Peak memory | 3.7 GB | 9 GB | 4.5 GB |
| Saved in the cache | 6.3 MB | 6.6 MB | 79 MB |

The comparison against SINCA had no `where`, so it read all 137 stations to find the ones near the route. The cache keeps every row, and drawing 525 600 rows takes about 5 s by itself.

## Named places — `points:`

A source can be a set of named places with no values: a list written inline, or a table. It reads no files. It serves as the places a grid is sampled at.

```yaml
sources:
  LUGARES:
    points: {table: lugares.csv}          # columns name, latitude, longitude (renamable)
    # points: [{name: Centro, lat: -33.44, lon: -70.65}]

plots:
  modelo-en-lugares:
    type: timeseries
    compare: [CHIMERE]
    match: {onto: LUGARES}                # sample CHIMERE at the places
    per: [site]
```

(how-the-numbers-were-measured)=
## How the numbers were measured

- **Machine:** a cluster node with 48 cores and 377 GB of memory. ClimateGraph ran with `workers: 16`, as `ClimateGraph run`, in December 2026. The data was read from the cluster's shared file system.
- **First run:** the first run of that configuration in the session. The operating system may already have held some files in memory from earlier work.
- **Repeat:** the same configuration again with `--force`, which computes every step again.
- **Times:** wall-clock times, including about 2.5 s to start the 16 workers.
- **Peak memory:** summed over the main process and its workers.
