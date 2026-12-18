Plot
====

:mod:`ClimateGraph.plot`

Purpose
-------

Drawing, and nothing else. By the time a figure reaches
:func:`~ClimateGraph.plot.render.render`, the planner (:doc:`products`) has read,
selected, compared, aggregated and reduced its data. ``render`` receives a
:class:`~ClimateGraph.products.runner.FigureData` (the plot, its tokens, and each
layer's arrays) and writes one file.

Drawing a figure
----------------

.. code-block:: text

   render(figure, cfg)
        ↓
   by plot type:
     spatial-map, spatial-overlay   _draw_map       map axes, one colour scale, layers
     scatter                        _draw_scatter   x against y, one-to-one line
     timecycle                      _draw_cycle     grouped by time_buckets, band on the first
     timeseries, custom             _draw_layers    every layer's primitive, then decorations
        ↓
   title, "not co-sampled" note, reference lines and named ticks
        ↓
   filename from the template, written to output/<plot name>/

``timeseries`` and ``custom`` go through the same path: a ``timeseries`` is a
preset of ``series`` layers. The maps and ``timecycle`` also draw with primitives,
around their own axes set-up. See :doc:`primitives`.

The plot types
--------------

Every figure below is a real output. :doc:`../getting-started/examples` shows the control file
that produced each one.

.. list-table::
   :header-rows: 1
   :widths: 20 38 42

   * - Type
     - Draws
     -
   * - ``timeseries``
     - One line per compared source over time
     - .. image:: /_static/examples/timeseries.png
          :alt: Two lines over time
   * - ``timecycle``
     - An average cycle over a time bucket; the first source gets a standard-deviation band
     - .. image:: /_static/examples/timecycle.png
          :alt: Mean diurnal cycle with a spread band
   * - ``scatter``
     - Value against value for exactly two sources
     - .. image:: /_static/examples/scatter.png
          :alt: Modelled against observed values
   * - ``spatial-map``
     - One source on a map: filled contours for a grid, coloured points for stations or rows
     - .. image:: /_static/examples/spatial-map.png
          :alt: Filled contour map of a modelled field
   * - ``spatial-overlay``
     - A grid with station points drawn over it, on one colour scale
     - .. image:: /_static/examples/spatial-overlay.png
          :alt: Station points over a gridded field
   * - ``custom``
     - Layers of primitives on shared axes; see :doc:`primitives`
     - .. image:: /_static/examples/custom.png
          :alt: Two series composed on shared axes

Names and titles
----------------

Titles and filenames are templates with the tokens ``{site}``, ``{var}``,
``{where}``, ``{when}`` and ``{source}``. Both follow one rule: what is written is
kept, plus every axis the figures fan out over that it does not already name. So
two figures never write to one path, and a fan-out never repeats a title. In
filenames, names are made path-safe (accents folded, spaces to dashes).

Style
-----

``style:`` is the only thing that reaches matplotlib: figure options (``figsize``,
``layout``, ``facecolor``, …) and save options (``dpi``, ``format``,
``transparent``, ``bbox_inches``, …). ``environment.figure`` gives the default
format and resolution. :mod:`ClimateGraph.plot.axes` holds what both drawing paths
share: these options, reference lines and named ticks.

Keep in mind
------------

The map colour scale spans every layer
   It goes from the smallest to the largest value of every layer, the whole grid
   included, not only what ``bbox`` shows.
