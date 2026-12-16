Architecture overview
=====================

ClimateGraph turns a declarative control file into figures. The user describes what
data exists, which places and periods to look at, and what to draw. The framework
works out the rest: which files to read, how to bring sources of different shapes
onto one support, what to compute, in what order, and what it already computed on an
earlier run.


The idea
--------

Environmental data arrives in formats and layouts that have little in common: a
model writes a gridded NetCDF, one monitoring network writes a CSV per station,
another writes a CSV per variable, a mobile sensor writes one row per measurement.
Comparing two of them normally means writing code that knows about both.

ClimateGraph reads every source into one of three **forms**, by the shape of what
the data describes:

- ``Grid``: a field on cells, ``(time, [z], y, x)``;
- ``Points``: fixed places, ``(time, site)``;
- ``Obs``: rows, each with its own place and time, ``(obs)``.

Inside a form everything is uniform. The interactions *between* forms, such as
sampling a grid at stations or along a route, are written once as **operators**.
A plot can then say *compare X and Y* without knowing how X and Y are stored.

The second idea is that **sources describe, plots ask, and the planner reads the
union**. A source names files and how to read them, but no period or stations. Each
plot asks for its periods, places and variables. Before reading anything, the
planner works out what every figure needs, as a graph of steps. Each step runs once
and its result is saved, so a second run reads nothing.

The pipeline
------------

.. code-block:: text

   ClimateGraph run config.yaml
        │
        ▼
   CLI            the verbs: run, process, graph, check, migrate
        │
        ▼
   AppKernel      logging, the dask cluster, the run loop
        │
        ▼
   config         reads the file and its extends, validates every key
        │
        ▼
   products       the planner: figures → layers → a graph of steps
        │           ingest ─▶ select ─▶ units ─▶ compare ─▶ aggregate ─▶ reduce
        │             │          │                  │
        │           Source    Selection         Comparison     (ops)
        │             └─▶ Reader
        │
        ├──▶ cache     each small result saved; a valid one skips its chain
        │
        ▼
   plot.render    draws each figure from its layers' data, with the primitives

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Stage
     - Role
   * - :doc:`cli`
     - The verbs, each a thin call into the kernel or the config.
   * - :doc:`appkernel`
     - Sets up logging and the dask cluster, then plans, executes and draws.
   * - :doc:`config`
     - The control file: one validated model per block, ``extends`` and ``plots.defaults``, and ``migrate`` from v1.
   * - :doc:`data`
     - ``Source`` (a dataset described), the forms (a dataset read), the variable catalog and station tables.
   * - :doc:`reader`
     - The read lifecycle: a fixed sequence of hooks that subclasses plug into.
   * - :doc:`selection`
     - ``where``: which places a plot keeps.
   * - :doc:`ops`
     - Pure functions from forms to forms: select, sample, regrid, mask, aggregate, reduce. ``Comparison`` composes them.
   * - :doc:`products`
     - What each figure needs, the graph of steps, running it, and the cache.
   * - :doc:`plot`
     - Drawing: a figure's layers onto axes, then titles, names and files.
   * - :doc:`primitives`
     - Drawable layers. ``custom`` plots and every named type but ``scatter`` draw with them.
   * - :doc:`registry`
     - How a subclass becomes usable from a control file without anything outside it changing.
   * - :doc:`utils`
     - The shared toolbox: enums, time parsing, units, file naming, resampling backends.

Extending it
------------

Three families of class register themselves by name. Adding a member means writing
a subclass: there is no registration call, no central list of types, and no edit to
the configuration schema, which is assembled from the registries at import time.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Subclass
     - To support
   * - ``Reader``
     - a new format or file layout; it declares which form it reads into
   * - ``Primitive``
     - a new drawable layer for ``custom`` plots
   * - ``Decorator``
     - a new decoration drawn over the layers (``hline``, ``vline``)

A new operator is a function in ``ops/`` and a node kind in ``products/build.py``.

Current known limitations
-------------------------

- **Rows are compared, not combined.** Rows can be the support of a comparison, but
  two row sources cannot be compared with each other, and rows cannot be aggregated
  in time without first being binned onto a grid.
- **No time zones.** Sources are aligned with a fixed hour offset
  (``read: {time_offset: ...}``), which cannot follow daylight saving time.
- **One projection.** ``crs`` accepts only ``platecarree``.
- **Station CSVs are read whole.** The CSV readers have no time index, so every
  station file opened is read entirely.

Future work
-----------

``ROADMAP.md`` in the repository keeps the list, with code references.

- Satellite swaths (TROPOMI, MAIAC) as ``Obs`` sources, with column averaging
  kernels and a granule index.
- Make ``custom`` the only engine: the named plot types become presets of layers.
  ``timeseries`` already is one. ``timecycle`` and the maps draw with primitives but
  set up their own axes; ``scatter`` still draws by itself.
- Other consumers beside ``plots:``, such as ``statistics:``.


Modules
-------

.. toctree::
   :maxdepth: 1

   cli
   appkernel
   config
   data
   reader
   selection
   ops
   products
   plot
   primitives
   registry
   utils
