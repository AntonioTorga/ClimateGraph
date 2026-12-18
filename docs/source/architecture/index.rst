Architecture overview
=====================

ClimateGraph turns a declarative control file into figures. The user says what
data exists, which places and periods to look at, and what to draw. The framework
works out the rest: which files to read, how to bring sources of different shapes
onto one support, what to compute, in what order, and what it already computed on
an earlier run.

A datum goes through five objects between the YAML and the figure. Each step takes
one object and hands over the next without looking back: ``build`` reads no data,
``execute`` does not know the YAML, and the render does not know the sources. That
separation is what makes the cache and the ``graph`` verb possible.

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/pipeline.svg

The five stages and the objects passed between them. ``AppKernel.run`` chains
them, sets up logging and starts the dask workers. Only ``execute`` touches the
sources or the cache.


Two ideas
---------

**Every datum read has one of three forms.** Environmental data arrives in layouts
with little in common: a model writes a gridded NetCDF, one network writes a CSV per
station, another a CSV per variable, a mobile sensor one row per measurement.
ClimateGraph reads every source into one of three forms, by the shape of what the
data describes:

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/forms.svg

- ``Grid``: a field on cells, ``(time, [z], y, x)``, with 2-D latitude and longitude.
- ``Points``: fixed places, ``(time, site)``, each with its latitude, longitude and
  network.
- ``Obs``: rows, ``(obs)``, each with its own time and place: a mobile sensor, a
  satellite pixel.

Inside a form everything is uniform. The interactions *between* forms, such as
sampling a grid at stations or along a route, are written once, as **operators**.
A plot can then say *compare X and Y* without knowing how X and Y are stored.

One rule orders the rest: **a grid is never unfolded into rows**. A decade of a
regional model would be some 10¹¹ of them. When a grid meets stations or rows, it
is indexed at their places, and the result has their size. :doc:`data` shows the
forms side by side.

**Sources describe, plots ask, and the planner reads the union.** A source names
files and how to read them, but no period and no stations. Each plot asks for its
periods, places and variables. Before reading anything, the planner works out what
every figure needs, as a graph of steps. Each source is read once, for the union of
what its plots ask; each step runs once, and its result is saved, so a second run
reads nothing.


Comparing: one support
----------------------

``compare: [DMC, WRF]`` says which sources go together. To compare them they must be
at the same places and times. By default, the dense is sampled at the sparse:

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/support.svg

What ``Comparison`` does when ``match`` says nothing else. A ring marks the places of
the support, which end with two values: their own and the other source's. In the
network B panel, the hollow circles are the second network.

:doc:`ops` walks through ``sample_at`` step by step, and how a station is averaged
for a row that covers a period.


The whole flow
--------------

The chain from the top of this page, opened step by step. Each row is a stage: the
object on the left goes in, its functions run, and the object on the next row comes
out. The bars on the right mark which stages each verb reaches.

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/flow.svg

``check`` stops after validating (with ``--plan`` it also builds the plan),
``process`` after saving, and ``graph`` goes through everything but ``execute``
answers it from the cache alone.

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Module
     - Role
   * - :doc:`cli`
     - The verbs, each a thin call into the kernel or the config.
   * - :doc:`appkernel`
     - Sets up logging and the dask cluster, then plans, executes and draws.
   * - :doc:`config`
     - The control file: one validated model per block, ``extends`` and
       ``plots.defaults``, and ``migrate`` from the prototype's format.
   * - :doc:`data`
     - ``Source`` (a dataset described), the forms (a dataset read), the variable
       catalog and station tables.
   * - :doc:`reader`
     - The read lifecycle: a fixed sequence of hooks that subclasses plug into.
   * - :doc:`selection`
     - ``where``: which places a plot keeps.
   * - :doc:`ops`
     - Pure functions from forms to forms: select, sample, regrid, mask, aggregate,
       reduce. ``Comparison`` composes them.
   * - :doc:`products`
     - What each figure needs, the graph of steps, running it, and the cache.
   * - :doc:`plot`
     - Drawing: a figure's layers onto axes, then titles, names and files.
   * - :doc:`primitives`
     - Drawable layers. ``custom`` plots and every named type but ``scatter`` draw
       with them.
   * - :doc:`registry`
     - How a subclass becomes usable from a control file without anything outside it
       changing.
   * - :doc:`utils`
     - The shared toolbox: enums, time parsing, units, geometry, file naming, the
       resample engine.

Who depends on whom: ``products/`` is the only package that knows both the
configuration and the operators. ``config/`` reads no data (except the station
tables, for ``check``). ``data/``, ``selection/`` and ``ops/`` know nothing of plots.
``plot/render.py`` receives ``FigureData`` and imports nothing from ``data/`` or
``ops/``.


Seven rules the code takes for granted
--------------------------------------

A change that breaks one of these breaks something further away: the cache, the
``graph`` verb, or memory on a decade of data.

1. A ``Grid`` is never unfolded into rows: ``Grid.to_obs`` raises an error.
2. A step's key is computed before it runs, from the configuration alone.
3. Operators never change their input: they return a new form and record its
   history.
4. Configuration models hold what the user wrote, never engine objects.
5. What reaches ``render`` is already reduced and in its unit: the render does not
   process.
6. Only ``Source.ingest`` reads data, and only ``execute`` calls ``ingest``.
7. Small results are loaded into memory as soon as they exist; grids stay lazy.


Extending it
------------

Three families of class register themselves by name. Adding a member means writing
a subclass: there is no registration call, no central list of types, and no edit to
the configuration schema, which is assembled from the registries at import time.

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - To add
     - Write
   * - a file format
     - a ``Reader`` subclass in ``reader/reader/<topology>/``, with ``topology``,
       ``Options`` (what ``read:`` accepts), the hooks it needs, and
       ``file_time_spans`` if files tell their period by name or header. See
       :doc:`reader`.
   * - a drawable layer
     - a ``Primitive`` subclass in ``plot/primitives.py``, with its config,
       ``required_vars`` if it reads several roles, and ``render``. See
       :doc:`primitives`.
   * - a decoration
     - a ``Decorator`` subclass (``hline``, ``vline``).
   * - an operator
     - a function in ``ops/`` (form → form, recording history), a
       ``graph.add("<op>", …)`` in ``products/build.py``, a branch in
       ``runner._run``, and an abbreviation in ``cache.SHORT_OPS``. Its ``params``
       must determine the result completely: they are its cache key.
   * - a named plot type
     - its model in ``config/plots.py`` and its layers in ``needs_of``; a
       ``_draw_*`` in ``render`` only if ``_draw_layers`` is not enough.

Current limitations and planned work are listed in :doc:`../home/future-work`.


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
