Products
========

:mod:`ClimateGraph.products`

Purpose
-------

The planner. Before reading anything, it works out what every figure needs, as a
graph of steps. Each step runs once, however many figures use it, and its result is
saved. A second run loads the saved results and reads no source.

.. code-block:: text

   build(cfg)        figures → layers → steps          products/build.py
        ↓
   execute(plan)     steps the figures need, in order   products/runner.py
        ↓              (saved ones loaded, the rest run and saved)
   assemble(plan)    each figure's layers, ready to draw
        ↓
   render            plot/render.py

From figures to layers
----------------------

:mod:`~ClimateGraph.products.slots` lists the combinations a plot opens figures
over: every ``var``, ``when`` and ``where``, crossed. ``site`` is opened later,
from the stations the data holds, because a ``where`` by attribute only knows its
stations once the table is read.

:func:`~ClimateGraph.products.needs.needs_of` translates a figure into **layers**,
the data each primitive draws:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Plot type
     - Layers
   * - ``timeseries``
     - one ``series`` per compared source, ``x: time``
   * - ``timecycle``
     - as ``timeseries``; grouped by ``time_buckets`` when drawn
   * - ``scatter``
     - one layer with ``x`` and ``y`` roles, a source each
   * - ``spatial-map``
     - ``contourf`` for a grid, ``points`` for stations or rows
   * - ``spatial-overlay``
     - ``contourf`` for the grid, ``points`` for the stations
   * - ``custom``
     - its own layers and decorations, with the roles each primitive declares

The graph
---------

:class:`~ClimateGraph.products.graph.Graph` holds
:class:`~ClimateGraph.products.graph.Node` objects. A node is an operator, its
parameters and its inputs. Its key is a hash of all three, so it is known before
anything runs, and two identical steps are one node.

:func:`~ClimateGraph.products.build.build` adds, per plot × period × place:

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/chain.svg

A dashed step exists only when needed.

- ``ingest``: one per source, with the union of the variables, periods and stations
  its uses ask for. The source's definition is part of its key, so changing a path
  or a native variable invalidates it.
- ``select``: the period and the ``where``.
- ``units``: each variable to its display unit, when one is declared.
- ``compare``: every compared source on the support, with ``match`` and all its
  defaults in the key.
- ``pick``: one source out of the comparison; a view, never saved.
- ``aggregate``: the ``timestep``, with each variable's method.
- ``reduce``: a grid layer reduced to the axes it draws. Station layers are reduced
  when the figure is assembled, once the station is chosen.

In an example with WRF against DMC, two ``timeseries`` (monthly and yearly) over three
stations and five variables, the graph has 13 steps: two reads, one comparison
shared by all 30 figures, and four aggregations. A second run loads the four
aggregations from the cache and opens no source.

``ClimateGraph check --plan`` prints the plan with
:func:`~ClimateGraph.products.describe.describe`: what each source reads, which
steps are shared, and which the cache holds.

Running it
----------

:func:`~ClimateGraph.products.runner.execute` starts from the steps the figures
read and walks back through their inputs. A step whose result is saved and valid
stops the walk: nothing before it runs. The steps left run in order. Station and
row results, and reduced grid layers, are loaded into memory; grids stay lazy until
a reduction pulls only what it needs.

:func:`~ClimateGraph.products.runner.assemble` builds each figure's
:class:`~ClimateGraph.products.runner.FigureData`: its tokens (``var``, ``when``,
``where`` and, with ``per: site``, ``site`` and ``network``) and its layers'
arrays. A figure whose observation layers are all empty is skipped, with a message.

The cache
---------

:class:`~ClimateGraph.products.cache.Cache` saves each step's result as a NetCDF
file in ``environment.cache`` (default ``output/cache``).

- **What is saved:** every result that is not a grid with time: stations, rows and
  reduced grid layers. ``ingest`` and ``pick`` are never saved.
- **Name:** the step, sources, place and period, plus four characters of the key:
  ``cmp_DMC+WRF_prueba_2015-2019_3f9a.nc``, ``red_WRF_PM25_20210608_77de.nc``.
- **Manifest:** an attribute inside the file with the step's key, the steps before
  it, the definitions of its sources, and the files each source would open, with
  their sizes and modification times.
- **Valid** while the format version and the key match, and the files of its sources
  have the same names, sizes and modification times. Checking opens no data file.
- **Explained:** a file with the same name and another key is compared with the new
  step, and the log says what changed (``radius 10 km → 20 km``, or which source
  files changed).
- **Written** to a temporary file and renamed, so an interrupted run never leaves a
  half-written result.

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/cache.svg

How ``execute`` decides, for each step it needs. A loaded step prunes everything
before it: a source is read only if something that needs it is missing.

With ``graph``, a missing or stale step raises
:class:`~ClimateGraph.products.cache.CacheMiss` listing them.
