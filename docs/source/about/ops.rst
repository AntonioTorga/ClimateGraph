Operators
=========

:mod:`ClimateGraph.ops`

Purpose
-------

Operators are pure functions from forms to forms. Each takes one or more forms
and parameters, returns a new form, and records what it did in the result's
history. They hold no state; the neighbour searches are kept by the resample
engine (:doc:`utils`). The planner (:doc:`products`) calls them, one
graph node per call.

The operators
-------------

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Operator
     - Does
   * - :func:`~ClimateGraph.ops.select.select`
     - Keeps the periods asked for and applies a ``where`` (see :doc:`selection`).
   * - :func:`~ClimateGraph.ops.sample.sample_at`
     - A source's values at another form's places, in the form of that other one:
       grid → stations, grid → rows, stations → rows. See the support rules below.
   * - :func:`~ClimateGraph.ops.regrid.regrid`
     - A grid onto another grid's cells: the finer one averaged onto the coarser.
   * - :func:`~ClimateGraph.ops.mask.mask_like`
     - Co-sampling: NaN wherever the other form has no valid value of the same variable.
   * - :func:`~ClimateGraph.ops.aggregate.aggregate_time`
     - Time steps into longer intervals (``timestep``), each variable with its own
       ``aggregate`` method. Keeps ``sum`` and ``count`` beside the result. Refuses
       rows: they have no fixed place to aggregate at.
   * - :func:`~ClimateGraph.ops.bin.bin_rows`
     - Rows onto a grid's cells, per time bin: the mean of the rows in each cell.
   * - :func:`~ClimateGraph.ops.reduce.reduce`
     - Collapses named dimensions: ``{isel: 0}``, ``{sel: 850}``, ``mean``, ``min``,
       ``max``, ``sum``.

Comparison
----------

:class:`~ClimateGraph.ops.compare.Comparison` is the ``compare`` and ``match`` of one
plot. :meth:`~ClimateGraph.ops.compare.Comparison.support_of` picks the support, and
:meth:`~ClimateGraph.ops.compare.Comparison.apply` brings every source onto it:
first to the variable's display unit, then ``sample_at`` or ``regrid``, then
``mask_like`` when co-sampling.

The rule is to sample the dense at the sparse:

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Sources
     - Support
   * - with rows
     - the rows; two row sources are not supported yet
   * - with stations, no rows
     - the union of every network's stations
   * - grids only
     - the coarsest grid; with equal resolution, the first in ``compare``
   * - ``match.onto``
     - the source it names, drawn or not

How a source is brought to the support:

.. list-table::
   :header-rows: 1
   :widths: 22 39 39

   * - From → to
     - In space
     - In time
   * - grid → stations
     - nearest cell within ``radius`` (default 1.5 cells); ``gaussian`` weighs the 8 nearest
     - same times
   * - grid → rows
     - as above
     - nearest grid time within ``dt`` (default half the grid's step); for a row with a
       period, the grid values inside it, collapsed with the variable's ``aggregate``
   * - stations → rows
     - stations within ``radius`` (required; at most the 16 nearest), averaged
     - station values within ±``dt``, or inside the row's period, collapsed with ``aggregate``
   * - stations → stations (``onto``)
     - nearest station within ``radius`` (required)
     - same times
   * - grid → grid
     - ``regrid``: the finer averaged onto the coarser
     - same times

Neighbours
----------

``sample_at``, ``regrid`` and ``bin_rows`` move values between places through the
resample engine (:class:`~ClimateGraph.utils.resample_engine.ResampleEngine`): it
finds each target place's neighbours, weighs them, and gathers or averages the
values. The search is kept per pair of geometries, so a ``per: site`` over N
stations, or several plots sampling the same grid at the same stations, search once.

Principles
----------

- **A grid is never unfolded into rows.** ``sample_at`` indexes the grid at the
  rows' places and times; the result has the size of the rows.
- **Co-sampling is the default.** A sampled source is blanked where the support has
  no value, so both sides of a comparison cover the same places and times.
- **Aggregating keeps the counts.** ``aggregate_time`` keeps ``sum`` and ``count``,
  so a mean of means can be weighted.
