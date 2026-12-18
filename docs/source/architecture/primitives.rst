Primitives
==========

:mod:`ClimateGraph.plot.primitive` — :mod:`ClimateGraph.plot.primitives` —
:mod:`ClimateGraph.plot.decorators`

Purpose
-------

A primitive is one drawable layer. A ``type: custom`` plot composes several of
them onto shared axes, so a figure is described rather than chosen from a list.
The named plot types are presets of the same layers: a ``timeseries`` is one
``series`` layer per compared source.

The division of labour
----------------------

A primitive does **no data processing**. The planner (:doc:`products`) reads,
selects, compares, aggregates and reduces each layer's data to the axes it draws.
``render`` receives the prepared :class:`xarray.DataArray`, or an
:class:`xarray.Dataset` keyed by role, with the coordinate names bound to each axis.
It draws and returns the matplotlib artist. Nothing else.

Figure-level things (legends, colour bars, axis decoration) belong to the
orchestrator, which is what lets several primitives share one set of axes.

.. code-block:: text

   planner                               Primitive
   ───────                               ─────────
   ingest, select, units
   compare, aggregate
   reduce to the layer's axes
        │
        └── prepared data ─────────────▶ render(ax, data, x=, y=, label=)
                                              └── returns the artist

The primitives
--------------

.. list-table::
   :header-rows: 1
   :widths: 22 18 60

   * - Type
     - Needs
     - Draws
   * - ``series`` (``line``)
     - ``x``
     - A line along one coordinate
   * - ``band`` (``fill_between``)
     - ``x``
     - A shaded spread: ``std`` or ``minmax`` of what is reduced, or two variables
   * - ``contourf``
     - ``x``, ``y``
     - Filled contours
   * - ``contour``
     - ``x``, ``y``
     - Contour lines, optionally labelled
   * - ``raster`` (``pcolormesh``)
     - ``x``, ``y``
     - A cell-by-cell colour mesh
   * - ``points`` (``scatter``)
     - ``x``, ``y``
     - Coloured points
   * - ``arrows`` (``quiver``)
     - ``x``, ``y``
     - Vectors from ``u``/``v`` or ``speed``/``direction``
   * - ``gradient``
     - ``x``, ``y``
     - Arrows along the gradient of a field
   * - ``rose`` (``windrose``)
     - polar axes
     - Counts or a statistic binned by angle and radius

Each declares ``required_coords``, checked when the config is validated, and whether
it wants a legend or a colour bar. A primitive that draws several variables
(``arrows``, ``rose``) declares them with ``required_vars``, by role; each role may
name its own source.

Decorations
-----------

A decorator draws over the layers once they are drawn: ``hline`` and ``vline``.
Its ``at`` is a value, a date, or a statistic of a source's data (``mean``,
``p90``, ``argmax``…). A decoration's data skips the reduction of the rest, so a
statistic sees every value of its source in the figure's period.

Axis freedom
------------

``x`` and ``y`` name **coordinates**, not fixed roles. A coordinate may be
two-dimensional (``longitude`` over ``(y, x)``), and everything not on an axis is
collapsed with the ``"*"`` entry of ``reduce``. The same data can be drawn against
time, against height, or against another coordinate, without a new plot type for
each.

Adding a primitive
------------------

.. code-block:: python

   class MyPrimitiveConfig(SubplotConfig):
       type: Literal["myprimitive"]

   class MyPrimitive(Primitive):
       config = MyPrimitiveConfig
       aliases = ["myprimitive", "myprim"]
       required_coords = frozenset({"x"})
       wants_legend = True

       def render(self, ax, data, *, x, y, label):
           ...

The same registry machinery as the other families applies; see :doc:`registry`.
The config models are gathered into a discriminated union, so the new type becomes
valid in a ``layers:`` list immediately. The schema adds the control file's spellings
(``source``, ``reduce``, ``style``) and refuses unknown keys.

Keep in mind
------------

Variable scope is mutually exclusive
   Either the plot sets ``vars`` and the whole composition is drawn once per
   variable, or each layer sets its own ``var`` for a fixed composition. Never both.

Styling goes under ``style``
   A layer's matplotlib options (``color``, ``linewidth``, …) go under its own
   ``style:``.
