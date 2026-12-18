Configuration file options
==========================

Everything ClimateGraph does is driven by one control file, in YAML or JSON. The
file says *what you want to see*. It never says how to compute it: which files to
open, in what order, and what is already saved from an earlier run is the planner's
work (see :doc:`../architecture/index`).


What a control file defines
---------------------------

Before writing one, answer six questions. Each one has its own block:

.. list-table::
   :header-rows: 1
   :widths: 34 18 48

   * - Question
     - Block
     - Example
   * - What data exists, and how is it read?
     - :doc:`sources`
     - WRF output in ``/data/wrf``; the DMC stations, one CSV each
   * - What does each variable mean?
     - :doc:`variables`
     - temperature is drawn in degC; rain is summed, not averaged
   * - Which places?
     - :doc:`where`
     - the stations of region 13; a polygon around Santiago
   * - What to draw, for which period, and how do the sources meet?
     - :doc:`plots`
     - monthly means of WRF against DMC at each station, 2015 to 2019
   * - Where do the figures go?
     - :doc:`environment`
     - ``./results/wrf-dmc``, as PNG, with 8 workers
   * - Does it build on another file?
     - :doc:`environment` (``extends``)
     - the same analysis for another year

The data flows through the blocks in the order below. Each block feeds one
step of the planner:

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/config-blocks.svg

A source never says which period or which stations to read. A plot asks for
them, and each source is read once, for the union of what its plots ask.


The skeleton
------------

.. code-block:: yaml

   extends: common.yaml          # optional: a file this one builds on

   environment:                  # required: where and how the run goes
     output: ./results/run1

   variables:                    # the variables plots may draw, and their units
     Temperatura: degC

   sources:                      # required: what data exists and how to read it
     DMC: { ... }
     WRF: { ... }

   where:                        # optional: named selections of places
     prueba: { ... }

   plots:                        # what to draw
     defaults: { ... }           # optional: merged under every plot
     mensual: { ... }

The names (``DMC``, ``prueba``, ``mensual``) are your own. Plots refer to
sources and selections by them.

A complete file, WRF against the DMC network at three stations:

.. code-block:: yaml

   environment:
     output: /data/figures/wrf-dmc        # relative paths are relative to this file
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
     anual: {timestep: year, title: DMC vs WRF — yearly means}

The two plots open one figure per station and variable: 3 × 2 each.


Principles
----------

The language follows a few rules. Knowing them makes the rest predictable:

- **Each fact is written once.** Stations, display units and shared plot settings
  each have one place.
- **Sources describe, plots ask.** A source names files and how to read them;
  the period (``when``) and the places (``where``) are chosen by each plot.
- **Selecting is not comparing.** ``where`` only selects. How two sources meet
  is ``compare`` and ``match``.
- **Anything unknown is an error.** What goes straight to matplotlib goes under
  ``style:``, and each reader's own options under ``read:``.
- **The number of figures can be read from the file.** ``per`` and the lists in
  ``vars``, ``when`` and ``where`` decide it, and ``check`` prints it.
- **A title never repeats.** The axes that split figures, and that a title does not
  name, are added to it.


How a file is read
------------------

- **Paths** are relative to the file that writes them, not to the folder the
  command runs from.
- **extends** lays this file over another (see :doc:`environment`).
- **plots.defaults** is merged under every plot, and what a plot writes wins
  (see :doc:`plots`).
- **Top-level keys starting with** ``.`` are ignored, so they can hold YAML anchors:

  .. code-block:: yaml

     .years: &years 2015-01-01 .. 2019-12-31
     plots:
       mensual: {when: *years, ...}

- **YAML reads some values as something else.** Quote a single ISO date
  (``when: "2021-06-08"``), write a year as a range (``when: 2019-01 .. 2019-12``,
  since ``2019`` alone is a number), and quote a short variable form inside an
  inline mapping (``{T: "T2 [K]"}``), where ``[`` opens a list.


Checking a file
---------------

.. code-block:: console

   $ ClimateGraph check config.yaml          # validate and count figures; reads no data
   $ ClimateGraph check config.yaml --plan   # also: what each source reads, what is cached

Every error is reported at once, each with its path in the file. These are real:

.. code-block:: text

   variables.PM25: unknown unit 'ug/m3' ('m3' is not defined in the unit registry)
   plots.serie: ['dpi', 'figsize'] go to matplotlib, so they belong under style: {dpi: ..., figsize: ...}.
   plots.serie: unknown source(s) ['WRF']. Sources: ['MODEL', 'STATIONS'].
   sources.MODEL.vars.PM10: variable '= exp(PM25) [ug/m**3]': Unsupported operation 'exp(PM25)': only arithmetic on declared variables and numeric constants is allowed.
   plots.mapa.per: site needs a station source in the plot.
   plots.mensual.where.prueba: no station 'Quinta Normall, Santiago' in ['DMC']. Close: ['Quinta Normal, Santiago'].

The schema needs no data, so a file can be checked on a machine without it.
``check`` then looks at the disk too: that files exist, that the station tables
have the columns a ``where`` filters on, and that every station named exists.

The other verbs (``run``, ``process``, ``graph``, ``migrate``) are described in
:doc:`../architecture/cli`.


The blocks
----------

.. toctree::
   :maxdepth: 1

   environment
   variables
   sources
   where
   plots
   datasets
   migrating
