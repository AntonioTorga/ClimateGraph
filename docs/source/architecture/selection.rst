Selection
=========

:mod:`ClimateGraph.selection`

Purpose
-------

A selection is one entry of ``where:``: which places a plot keeps. It only keeps
places. It never moves data onto another support; bringing sources together is
:doc:`ops`' ``Comparison``.

:class:`~ClimateGraph.selection.selection.Selection` replaces the prototype's ``Domain``, which
reprojected, filtered and opened figures in one class.

Applying it
-----------

:meth:`~ClimateGraph.selection.selection.Selection.apply` takes a form and returns
a form of the same kind:

- ``Points`` and ``Obs`` **drop** what is outside: fewer stations or rows.
- ``Grid`` is **masked**: cells outside become NaN and keep their places, so the
  grid's shape and its sampling neighbours do not change.

Each key of the entry is a constraint, and a place must meet all of them:

.. list-table::
   :header-rows: 1
   :widths: 18 82

   * - Key
     - Keeps
   * - ``sites``
     - Stations by key or name (a list), or by a column of the station table
       (``{region: 13}``). Acts on stations only; a grid ignores it. With several
       networks, each is filtered with its own table.
   * - ``polygon``
     - Places inside one polygon, or a list of them, given as ``[lon, lat]`` vertices.
   * - ``shapefile``
     - Places inside the shapes whose ``field`` equals ``value`` (or one of a list).
   * - ``clip_to``
     - Places inside the footprint of another source.

:func:`~ClimateGraph.selection.selection.footprint` is the area a form covers. For a
grid it is the ring of its outer cells, followed cell by cell, so a projected grid's
curved edges are kept; its latitude–longitude box would include corners the grid
does not reach. Stations and rows cover their convex hull.

Every selection is recorded in the form's history.

Where it runs
-------------

In the planner, ``select`` is the step right after ``ingest``: the period of the
plot and its ``where`` are applied before units, comparison or aggregation. A
selection on stations also decides which station files are opened, so a ``where``
that names three stations reads three files.
