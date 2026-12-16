Utilities
=========

:mod:`ClimateGraph.utils`

Purpose
-------

Tools shared by more than one main module. Most of them operate on xarray, pandas,
strings and paths, and know nothing of the framework's own objects.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Module
     - Holds
   * - :mod:`~ClimateGraph.utils.general_utils`
     - Enums, path expansion and time parsing
   * - :mod:`~ClimateGraph.utils.dataset_utils`
     - Transforms on xarray objects, applied while reading
   * - :mod:`~ClimateGraph.utils.units`
     - The pint registry every conversion and unit check uses (with ``ppb``, ``ppm``)
   * - :mod:`~ClimateGraph.utils.table_utils`
     - Reading station tables and point lists (CSV or Excel), matching keys and names
   * - :mod:`~ClimateGraph.utils.plot_utils`
     - Filename and title templates, path-safe names, colour-level edges, binned statistics
   * - :mod:`~ClimateGraph.utils.geo_utils`
     - Distances on coordinate arrays, map extents
   * - :mod:`~ClimateGraph.utils.config_utils`
     - Splitting a ``SOURCE::VAR`` reference
   * - :mod:`~ClimateGraph.utils.resample_engine`
     - Every move of values between places: neighbours, weights, gathering, averaging
   * - :mod:`~ClimateGraph.utils.registry`
     - The registry mixin; see :doc:`registry`

General utilities
-----------------

``TimeUnitEnum`` is how a config's time units become objects. Each member carries
its pandas frequency (for ``timestep``), its xarray ``.dt`` accessor (for
``time_buckets``), its span in hours and its cycle length; the field annotations
``Timestep`` and ``TimeBucket`` reject the units that lack what they need, by name.
``ReductionMethodEnum`` carries the function alongside the name, so a config saying
``mean`` yields something callable.

:func:`~ClimateGraph.utils.general_utils.manage_path` expands a path, a glob or a
list of either into a list of existing files.

:func:`~ClimateGraph.utils.general_utils.manage_time_interval` turns a ``when``
string into a start and an end. It accepts ISO dates joined by ``..`` and the day-first
format (``1/1/2015 - 31/12/2019``), and treats a coarse date as *the interval
covering its own resolution*: ``2018-08`` and ``8/2018`` are all of August.

Dataset transforms
------------------

The readers' ``_finalize`` applies the first two after every read, after the time
offset. ``change_unit`` is behind the planner's ``units`` step.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Function
     - Does
   * - ``dim_reduction``
     - Per-dimension selection or reduction: a source's ``reduce``
   * - ``apply_operation``
     - The ``= expression`` and ``operation`` of a variable
   * - ``change_unit``
     - Converts between pint units

``apply_operation`` parses the expression through Python's AST and evaluates only
the node types it allows, so a config string cannot execute arbitrary code.

``_record`` appends a timestamped line to a dataset's ``history`` attribute at
every step that changes it, readers and operators alike. A cached result therefore
carries a trace of everything done to it.

Resample engines
----------------

Every operator that moves values from one set of places to another goes through
:func:`~ClimateGraph.utils.resample_engine.get_engine`, which returns the shared
:class:`~ClimateGraph.utils.resample_engine.ResampleEngine`. The operators handle
time and forms; the engine handles space:

- ``neighbours`` and ``nearest``: each target place's nearest source places within a
  radius, kept per pair of geometries, so a ``per: site`` over N stations searches
  once.
- ``weighted``: those neighbours with their weights, ``nearest`` or ``gaussian``.
- ``gather``: a field's values at each target place, lazily; with weights, their
  weighted mean.
- ``average_into``: the mean of the source places that fall in each target cell, for
  fine onto coarse.

A backend supplies only the search. :class:`~ClimateGraph.utils.resample_engine.PyresampleEngine`
searches a KD-tree with pyresample; another backend subclasses ``ResampleEngine``,
implements ``_search`` and registers by name like a reader.

Keep in mind
------------

Day-first dates are day-first
   ``6/1/2021`` is the sixth of January. ISO dates (``2021-01-06``) avoid the doubt.

Unit conversion needs a declared unit
   A variable with no unit is passed through untouched.
