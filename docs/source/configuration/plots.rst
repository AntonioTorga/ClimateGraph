plots
=====

``plots`` says what to draw. Each plot asks for its variables, its period
(``when``) and its places (``where``), says which sources go together
(``compare``) and how they meet (``match``), and how many figures it opens
(``per``). Everything it asks for is read and computed once, shared with every
other plot that asks for the same (see :doc:`../architecture/products`).

.. code-block:: yaml

   plots:
     defaults:                         # merged under every plot
       compare: [DMC, WRF]
       when: 2015-01-01 .. 2019-12-31
     mensual:
       type: timeseries
       where: prueba
       per: [site]
       timestep: month
       title: "DMC vs WRF at {site}"
       style: {figsize: [12, 4]}


Fields every plot takes
-----------------------

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Field
     - Meaning
   * - ``type``
     - The plot type: see `Plot types`_.
   * - ``vars``
     - A list, or ``{var: unit}`` to draw in another unit. Omitted: the catalog
       variables that every source of the plot declares. More than one opens one
       figure per variable.
   * - ``when``
     - A period, or a list of them (one figure each). See `when`_.
   * - ``where``
     - A selection from :doc:`where`, or a list of them (one figure each).
   * - ``per``
     - Axes that open figures even with one value: ``site``, ``var``, ``where``,
       ``when``. See `Fan-out`_.
   * - ``reduce``
     - How the dimensions a figure does not draw collapse. See `reduce`_.
   * - ``title``, ``filename``
     - Templates with tokens. See `Names`_.
   * - ``xlabel``, ``ylabel``, ``colorbar_label``
     - Axis and colour-bar labels.
   * - ``grid``
     - Reference lines: ``true``, a number of lines (``12``), or
       ``{x, y, offset, color, alpha, linestyle, linewidth}``, where ``x`` and ``y``
       are a number of lines or ``ticks``.
   * - ``xticks``, ``yticks``
     - Named ticks: ``{0: Surface, 5: 850 hPa}``.
   * - ``style``
     - What goes to matplotlib, and only that: ``figsize``, ``dpi``, ``format``,
       ``layout``, ``facecolor``, ``transparent``, ``bbox_inches``, … A matplotlib
       key written at plot level is an error that points here.


Plot types
----------

.. list-table::
   :header-rows: 1
   :widths: 17 14 32 37

   * - Type
     - Aliases
     - Draws
     - Own fields
   * - ``timeseries``
     - ``ts``, ``time-series``
     - one line per source over time
     - ``compare``, ``match``, ``timestep``
   * - ``scatter``
     - ``sc``
     - value against value, with the 1:1 line; ``compare[0]`` on x
     - ``compare`` (exactly two), ``match``, ``timestep``, ``dimension`` (what
       each point is; default ``time``)
   * - ``timecycle``
     - ``cycle``, ``time cycle``
     - the mean cycle; the first source gets a ±1 standard deviation band
     - ``compare``, ``match``, ``timestep``, ``time_buckets`` (``minute``,
       ``hour``, ``day``, ``dayofyear``, ``weekday``, ``week``, ``month``,
       ``quarter``, ``season``; default ``day``)
   * - ``spatial-map``
     - ``map``, ``sm``, ``spatialmap``
     - one source on a map: a grid as filled contours, stations or rows as points
     - ``source``, and the `Map fields`_
   * - ``spatial-overlay``
     - ``so``, ``spatialoverlay``
     - a grid with stations drawn over it, on one colour scale
     - ``sources: [grid, stations]``, and the `Map fields`_
   * - ``custom``
     - —
     - layers of primitives on shared axes
     - see `custom`_

.. code-block:: yaml

   plots:
     serie:
       type: timeseries
       compare: [DMC, WRF]
       timestep: month
     disp:
       type: scatter
       compare: [DMC, WRF]              # DMC on x, WRF on y
     ciclo:
       type: timecycle
       compare: [SINCA, CHIMERE]
       time_buckets: hour
     mapa:
       type: spatial-map
       source: CHIMERE
       cmap: YlOrBr
     overlay:
       type: spatial-overlay
       sources: [CHIMERE, SINCA]
       drop_nans: true

One example of each, with its figure, is in :doc:`../getting-started/examples`.

Map fields
~~~~~~~~~~

On both map types:

.. list-table::
   :header-rows: 1
   :widths: 24 18 58

   * - Field
     - Default
     - Meaning
   * - ``levels``
     - 10
     - number of colour levels
   * - ``cmap``
     - ``viridis``
     - matplotlib colour map
   * - ``bbox``
     - from the data
     - ``[lon_min, lat_min, lon_max, lat_max]``
   * - ``padding``
     - 0.05
     - margin around the automatic extent, as a fraction of each span
   * - ``crs``
     - ``platecarree``
     - map projection (the only one for now)
   * - ``coastlines``, ``borders``
     - ``true``
     - drawn or not
   * - ``drop_nans``
     - ``false``
     - leave out stations with no value
   * - ``markersize``
     - 40
     - point size (``spatial-map`` only)

The colour scale spans the values of every layer, the whole grid included, not
only what ``bbox`` shows.


compare and match
-----------------

``compare`` lists the sources drawn together. Before drawing, they are brought to a
**common support**, so every source has a value at the same places and times. By
default, the dense is sampled at the sparse:

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Sources in the plot
     - Support
   * - a grid and a station network
     - the network's stations; the grid is sampled at them
   * - a grid and several networks
     - the union of their stations; the grid is sampled at all of them, and each
       network has values only at its own
   * - networks only
     - the union, unpaired
   * - two grids
     - the coarser grid; the finer is averaged onto it (same resolution: the first
       in ``compare``)
   * - a grid or a network, and rows
     - the rows

How this is done, pair by pair, is drawn in :doc:`../architecture/ops`.

``match`` says how:

.. list-table::
   :header-rows: 1
   :widths: 14 56 30

   * - Key
     - Meaning
     - Default
   * - ``radius``
     - how far a place may be from the nearest source place: metres, or a quantity
       (``10 km``)
     - a grid cell and a half
   * - ``method``
     - ``nearest``, or ``gaussian`` (the 8 nearest cells, weighted by distance)
     - ``nearest``
   * - ``dt``
     - time tolerance against rows (``30min``)
     - half the source's step
   * - ``onto``
     - the source whose places are the support; it need not be drawn
     - from the table above
   * - ``cosample``
     - blank a sampled source where the support has no value
     - ``true``
   * - ``support``
     - ``common``, or ``own``: each source over its own places, with no common support
     - ``common``

**Co-sampling is the default.** A sampled source is blanked wherever the support
has no value, so every line covers the same places and hours. A figure whose
observations are all empty is skipped, with a message.

``compare: [CHIMERE]`` with ``match: {onto: DMC}`` samples CHIMERE at DMC's
stations without drawing DMC.

``match: {support: own}`` draws each source over its own places: the whole network
against the whole grid. It compares different things, so it is an explicit
override, the figure is marked *not co-sampled*, and ``onto`` is refused.

With ``per: [site]`` and several networks, figures open per network and station,
and the title names the network.


when
----

.. code-block:: yaml

   when: 2015-01-01 .. 2019-12-31        # ISO, with " .. "
   when: 2018-01 .. 2018-08              # January to the end of August
   when: "2021-06-08"                    # one day: quoted
   when: 1/1/2015 - 31/12/2019           # day first, "-" or "to"
   when: 6/2021                          # all of June 2021
   when: [2018-01, 2018-02, 2018-03]     # one figure per period

A coarse end covers its whole resolution: ``2018-08`` is all of August.

**Quote a single ISO date.** YAML reads ``2021-06-08`` as a date, not as text, and
the file is refused. A bare year (``2019``) is read as a number: write
``2019-01 .. 2019-12``. Ranges and months are text and need no quotes.


Fan-out
-------

Every axis with more than one value opens one figure per value:

- several ``vars``;
- a list in ``when``;
- a list in ``where``.

``per`` adds axes that open figures even with one value. It is mostly used for
``site``: one figure per station of the support, without listing them. The axes
multiply. ``ClimateGraph check`` prints the number of figures each plot writes (with
``per: [site]``, ``?``, since the stations are known only once read).


Names
-----

.. code-block:: yaml

   filename: pm25                      # a plain stem
   filename: "{var}/{site}"            # a template; subfolders are created
   title: "PM2.5 at {site} — {when}"

Tokens: ``{site}``, ``{var}``, ``{where}``, ``{when}``, ``{source}``. A token the
plot cannot supply is an error.

A name is kept as written, **plus** every axis the figures fan out over that it
does not already name. Without that, two figures would write to one path. With no
fan-out, you get exactly what you wrote. The title follows the same rule, so a
fan-out never repeats a title. A station is named by its table's ``id``. In
filenames, names are made path-safe: ``Peñalolén`` is written ``Penalolen``.

Figures go to ``<output>/<plot name>/``.


plots.defaults
--------------

.. code-block:: yaml

   plots:
     defaults:
       type: timeseries
       compare: [DMC, WRF]
       when: 2015 .. 2019
     mensual: {timestep: month}
     anual: {timestep: year}

``defaults`` is merged under every plot, the plot's own keys winning, after the
``extends`` chain is merged. Every key in it must be valid for every plot it lands
on: a ``compare`` in ``defaults`` breaks a ``spatial-map`` in the same file.


timestep
--------

``timestep`` aggregates in time before drawing, with each variable's
``aggregate`` (see :doc:`variables`). It takes ``minute``, ``hour``, ``day``,
``week``, ``month``, ``quarter``, ``year``, and ``month_end``, ``quarter_end``,
``year_end``; also ``daily``, ``monthly``, ``annual``, … and pandas frequencies
(``MS``, ``h``). The plain forms label each bucket with its start, the ``_end``
forms with its end.

Rows have no fixed place, so a ``timestep`` on a comparison whose support is rows
fails when the plot runs.


.. _plots-reduce:

reduce
------

.. code-block:: yaml

   reduce:
     z: {isel: 0}          # select by index
     level: {sel: 850}     # select by label
     member: mean          # mean | min | max | sum
     "*": max              # how every dimension not drawn collapses (default mean)

On a plot, ``reduce`` collapses what the figure does not draw. On a ``custom``
layer or decoration, its entries win over the plot's, ``"*"`` included. At a source
(``sources.X.reduce``, or inside one variable), it runs as the data is read and may
not hold ``"*"``.


custom
------

A ``custom`` plot is described layer by layer. Each layer is a **primitive** drawn
onto the same axes, and you choose which coordinate goes on ``x`` and ``y``. The
named types above are presets of this.

.. code-block:: yaml

   plots:
     compuesto:
       type: custom
       when: 2021-06-01 .. 2021-06-07
       vars: [PM25]                      # every layer draws PM25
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

Plot-level fields of ``custom``, besides the common ones: ``layers``,
``decorations``, ``compare`` and ``match`` (as above), ``timestep``,
``projection`` (``rectilinear`` or ``polar``), and ``angular`` for polar axes:

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - ``angular``
     - Meaning
   * - ``cycle``
     - a calendar bucket the angle comes from (``hour``, ``weekday``, ``month``, …)
   * - ``period``
     - what one turn is worth when the angle is not time (``360`` for a direction)
   * - ``zero``
     - where zero sits: ``top`` (default), ``right``, ``bottom``, ``left``, or a
       compass point (``N``, ``NE``, …)
   * - ``direction``
     - ``clockwise`` (default) or ``counterclockwise``
   * - ``rlabel_position``
     - the angle of the radial labels

Layers
~~~~~~

Fields every layer takes:

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - Field
     - Meaning
   * - ``type``
     - the primitive, below
   * - ``source``, ``var``
     - what the layer draws; ``var`` may be qualified (``DMC::Temperatura``)
   * - ``x``, ``y``
     - the coordinate on each axis; it may be 2-D (``longitude`` on ``(y, x)``)
   * - ``when``
     - a period for this layer alone, winning over the plot's
   * - ``reduce``
     - how this layer's other dimensions collapse; everything not on an axis is
       collapsed with ``"*"``, ``mean`` by default
   * - ``unit``, ``label``, ``style``
     - the unit drawn, the legend label, matplotlib options for this layer

The primitives:

.. list-table::
   :header-rows: 1
   :widths: 24 12 64

   * - Primitive (aliases)
     - Needs
     - Own fields
   * - ``series`` (``line``)
     - ``x``
     - —
   * - ``band`` (``fill_between``, ``envelope``)
     - ``x``
     - ``spread: std`` or ``minmax`` (with ``k``, default 1), or ``lower`` and
       ``upper``; ``alpha``
   * - ``contourf`` (``contour_fill``, ``contourfill``)
     - ``x``, ``y``
     - ``levels``, ``cmap``
   * - ``contour`` (``contour_lines``, ``contourlines``)
     - ``x``, ``y``
     - ``levels``, ``colors``, ``linewidths``, ``clabel``
   * - ``raster`` (``pcolormesh``, ``mesh``)
     - ``x``, ``y``
     - ``cmap``, ``vmin``, ``vmax``
   * - ``points`` (``scatter``)
     - ``x``, ``y``
     - ``markersize``, ``cmap``, ``edgecolor``, ``drop_nans``
   * - ``arrows`` (``quiver``)
     - ``x``, ``y``
     - ``u`` and ``v``, or ``speed`` and ``direction``; ``thin``, ``normalize``,
       ``scale``, ``color``, ``pivot``
   * - ``gradient`` (``grad``)
     - ``x``, ``y``
     - ``thin``, ``normalize``, ``descending``, ``scale``, ``color``, ``pivot``
   * - ``rose`` (``windrose``, ``polar_bin``)
     - polar axes
     - ``angle`` and ``radius`` (variables), ``angle_period``, ``angle_bins``,
       ``radius_bins``, ``levels``, ``statistic``, ``min_count``, ``cmap``

``band`` with ``lower`` and ``upper`` takes its edges from two variables, possibly
of two sources (``lower: DMC::PM25``). ``arrows`` and ``rose`` read two variables
at once.

Decorations
~~~~~~~~~~~

Decorations are drawn over the layers:

.. list-table::
   :header-rows: 1
   :widths: 24 76

   * - Decoration (alias)
     - Draws
   * - ``hline`` (``threshold``)
     - a horizontal line at ``at``
   * - ``vline`` (``marker``)
     - a vertical line at ``at``

``at`` is a number, a date, a statistic of the data (``mean``, ``median``, ``min``,
``max``, ``p10`` … ``p99``, ``argmax``, ``argmin``), or a list of them, one line
each. A statistic needs a ``source`` (and a ``var`` when the plot has none). A
decoration takes the layer fields ``source``, ``var``, ``x``, ``when``, ``reduce``,
``unit``, ``label`` (with ``{at}`` in it) and ``style``.

.. code-block:: yaml

   decorations:
     - {type: hline, at: 50, label: Daily norm (50)}
     - {type: hline, source: STATIONS, at: [mean, p95], label: "Observed {at}"}
     - {type: vline, source: STATIONS, x: time, at: argmax, reduce: {site: mean}, label: Peak}

Every primitive and decoration has an example in ``docs/examples/configs/``.


Things to keep in mind
----------------------

- ``style`` takes figure and savefig options only. Everything else on a plot is
  a ClimateGraph field.
- ``plots.defaults`` lands on every plot: keep there only keys every plot in the
  file accepts.
- ``per: [site]`` does not apply to rows.
