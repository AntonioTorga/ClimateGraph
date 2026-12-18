sources
=======

``sources`` says what data exists and how to read it: which reader, which files,
which variables and, for a network, which stations. A source never says which
period or which stations to read. The plots ask for those, and each source is read
once, for the union of what its plots ask (see :doc:`../architecture/data`).

.. code-block:: yaml

   sources:
     WRF:
       reader: wrf                          # the reader decides the form
       path: /data/wrf/wrfout_d02_{year}-*  # a glob, a list of globs, or one path
       vars: { ... }                        # the variables to read
       reduce: {z: {isel: 0}}               # optional: reduce dimensions at read time
       read: {time_offset: -3}              # optional: the reader's own options


Keys
----

.. list-table::
   :header-rows: 1
   :widths: 14 86

   * - Key
     - Meaning
   * - ``reader``
     - The file format, and with it the form the data takes: a grid, stations or
       rows. See `Readers`_.
   * - ``path``
     - A glob, a list of globs, or one path, with optional placeholders. See `path`_.
   * - ``vars``
     - The variables to read, under their canonical names. See `vars`_. Omitted:
       every file variable, under its own name.
   * - ``reduce``
     - Dimensions reduced as the data is read, for every variable (``z: {isel: 0}``).
       See :ref:`plots-reduce` for the vocabulary; ``"*"`` is not allowed here.
   * - ``sites``
     - The station table: ``{table, key, id}``. See `sites`_.
   * - ``points``
     - Instead of all of the above: named places with no values. See `points`_.
   * - ``read``
     - The options the reader declares. See `Readers`_.


Readers
-------

The reader is chosen by name. It decides the form of the data (see
:doc:`../architecture/data`). Every reader takes these ``read:`` options:

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - Option
     - Meaning
   * - ``time_offset``
     - hours added to the time coordinate (``-3``: UTC to Chilean summer time).
       ClimateGraph does not convert time zones otherwise.
   * - ``rename``
     - ``{name in the file: canonical name}`` for dimensions and coordinates
   * - ``chunks``
     - dask chunks to open the files with
   * - ``open_engine``
     - the xarray engine (``netcdf4``, ``h5netcdf``, …)
   * - ``load_mode``
     - ``safe`` (default) or ``unsafe``: whether files are checked before being combined
   * - ``save_to``
     - write what was read to a NetCDF file

and these are the readers, with their own options:

.. list-table::
   :header-rows: 1
   :widths: 20 10 44 26

   * - Reader
     - Form
     - Files
     - Own ``read:`` options
   * - ``wrf``
     - grid
     - ``wrfout_<domain>_<YYYY-MM-DD_HH:MM:SS>``; the span of each file comes from
       its name
     - —
   * - ``chimere``
     - grid
     - ``chim_<run>_<YYYYMMDDHH>_<hours>_<suffix>.nc``; the span from its name.
       Match the output files only (``*_fdcyt.nc``), not emissions or restarts
     - —
   * - ``defaultgrid``
     - grid
     - CF NetCDF with ``time``, ``latitude``, ``longitude``
     - —
   * - ``station-per-file``
     - stations
     - one CSV per station, named after its key; one column per variable. Needs ``sites``
     - ``time_col`` (default ``timestamp``)
   * - ``single-file``
     - stations
     - one CSV holding every station, keyed by a column. Needs ``sites``
     - ``time_col`` (default ``local_date``)
   * - ``variable-per-file``
     - stations
     - one CSV per variable, one column per station. Needs ``sites``
     - ``time_col`` (default ``Fecha``); ``var_files``: ``{variable: file}``
   * - ``defaultpointsurface``, ``dmc``, ``sinca``
     - stations
     - NetCDF on ``(time, site)``, with latitude and longitude per site
     - —
   * - ``mobile-csv``
     - rows
     - CSVs with one row per measurement: a time, a place and the values
     - ``time_col`` (default ``time``), ``lat_col``, ``lon_col``; ``start_col`` and
       ``end_col`` for rows that cover a period

:doc:`datasets` describes the files each reader expects in detail, what they
become once read, and what reading a year of them costs.


path
----

A glob, a list of globs, or one path. Three placeholders take their values from
what the plots ask for:

- ``{year}``, ``{month}``: the years (months) of the ``when`` of every plot that
  uses the source. With no ``when``, they act as ``*``.
- ``{site}``: the stations the plots ask for (needs ``sites``). With no station
  asked for, every station in the table.

Grid readers open only the files whose time span meets some plot's ``when``. A
period with no files gives a warning naming the source and the years, and the run
goes on. The CSV readers have no time index: every file opened is read whole.


vars
----

.. code-block:: yaml

   vars:
     Temperatura: T2 [K]                          # file variable T2, in kelvin
     U10: U10                                     # no unit: never converted
     VelViento: = (U10**2 + V10**2)**0.5 [m/s]    # computed from other variables of this source
     O3: {name: O3, unit: ppb, reduce: {z: {isel: 0}}}   # long form; reduce for this variable alone
     CO: {name: CO, unit: ppm, operation: "x / 1000"}    # x is the file variable itself

- **Short form:** ``name [unit]`` or ``= expression [unit]``.
- **Long form:** ``{name, unit, operation, reduce}``.
- **List form:** ``vars: [NO2, CO]`` keeps those file variables, under their own
  names and with no units.

The key is the canonical name, the one :doc:`variables` and the plots use. The unit
in brackets is the **native** unit: what the file holds. Conversion to the display
unit happens later.

An expression or ``operation`` is arithmetic only: ``+ - * / **``, numbers, the
variables this source declares, and ``x`` for the variable itself. It runs in
native units, before any conversion. ``exp()`` and other functions are an error.

Inside an inline YAML mapping, quote the short form: ``{T: "T2 [K]"}``.


sites
-----

A network's station table:

.. code-block:: yaml

   sites:
     table: /data/dmc/stations.csv   # CSV, or Excel by suffix
     key: station                    # the column that matches the data's station ids (the file names)
     id: name                        # the column that names each station in titles and filenames

The CSV station readers need it. ``id`` defaults to ``key``. Station ids must be
unique within a source.

A ``where`` picks stations by ``key`` or by ``id``, or by any column of the table
(see :doc:`where`). Each station read carries the table's columns as
coordinates, and ``network``, the name of its source.


points
------

A source can be a set of named places with no values, written inline or read from
a table. It opens no files. It is where a grid is sampled:

.. code-block:: yaml

   sources:
     LUGARES:
       points: [{name: Centro, lat: -33.44, lon: -70.65}, {name: Cordillera, lat: -33.35, lon: -70.30}]
       # points: {table: lugares.csv}        # columns name, latitude, longitude

   plots:
     modelo-en-lugares:
       type: timeseries
       compare: [WRF]
       match: {onto: LUGARES}               # sample WRF at the places
       per: [site]
