Data
====

:mod:`ClimateGraph.data`

Purpose
-------

Two halves of one idea. A **source** is a dataset *described*: which files, which
reader, which variables. A **form** is a dataset *read*: an
:class:`xarray.Dataset` in one of three shapes, with the same dimensions and
coordinate names whatever file it came from.

:doc:`../configuration/datasets` lists what each reader accepts and what it costs.

Source
------

:class:`~ClimateGraph.data.source.Source` wraps one entry of ``sources:``. It knows
the files and the reader, but no period or stations: those come from the plots.

:meth:`~ClimateGraph.data.source.Source.files` picks the files for a request:

- ``{year}`` and ``{month}`` in the path take the years (months) of the periods
  asked for; ``{site}`` the stations asked for;
- with no placeholder, the reader's
  :meth:`~ClimateGraph.reader.Reader.file_time_spans` tells each file's time span
  (from the file name, or the file's time coordinate alone) and files outside every
  period are left out;
- a period with no file is a warning naming the source and the years.

:meth:`~ClimateGraph.data.source.Source.ingest` reads the files through the reader
and returns a form, trimmed to the periods asked for, with each variable's unit in
its ``units`` attribute. A ``points:`` source returns its places without reading
anything.

The forms
---------

.. list-table::
   :header-rows: 1
   :widths: 14 30 56

   * - Form
     - Dimensions
     - Coordinates
   * - :class:`~ClimateGraph.data.forms.Grid`
     - ``(time, [z], y, x)``
     - ``latitude`` and ``longitude`` on ``(y, x)``
   * - :class:`~ClimateGraph.data.forms.Points`
     - ``(time, site)``
     - ``latitude``, ``longitude``, ``network`` and the station table's columns, on ``site``
   * - :class:`~ClimateGraph.data.forms.Obs`
     - ``(obs)``
     - ``time``, ``latitude``, ``longitude`` on ``obs``; optionally ``time_bnds`` on ``(obs, bnds)``
   * - :class:`~ClimateGraph.data.forms.Reduced`
     - what is left
     - the result of collapsing a form's places: a series, or one value per time

Every form shares the :class:`~ClimateGraph.data.forms.Form` interface: its
geometry, read from coordinates without loading values; its time extent; units per
variable, kept in attributes so they survive NetCDF and the cache; and a history of
the operators applied to it.

The reader decides the form: a reader declares a topology, and
:func:`~ClimateGraph.data.forms.form_kind` maps it to ``grid``, ``points`` or ``obs``.

A ``Grid`` is never unfolded into ``Obs``. A decade of a regional model is around
10¹¹ rows; when a grid meets stations or rows, it is sampled at their places
(see :doc:`ops`).

.. container:: diagram

   .. raw:: html
      :file: ../_static/diagrams/forms-detail.svg

The three forms side by side: how each holds its data in xarray, where place and
time live, and the paths from one to another. The shaded column of ``Points`` is one
station; the shaded cell of ``Grid``, one series in time. The ``Obs`` values are an
example.

Variables
---------

:class:`~ClimateGraph.data.variables.Catalog` is the ``variables:`` block: each
variable's display unit and its ``aggregate`` method. :func:`~ClimateGraph.data.variables.to_unit`
converts an array from the unit it records to another, with pint; ``ppb`` and
``ppm`` are defined beside pint's own units. A variable with no recorded unit is
never converted.

Station tables
--------------

:class:`~ClimateGraph.data.stations.StationTable` reads a source's ``sites.table``
(CSV, or Excel by suffix): each station's key, its name (the ``id`` column) and its
attributes. A ``where`` matches stations against it by key, by name or by any
column. Station ids must be unique within a source.
