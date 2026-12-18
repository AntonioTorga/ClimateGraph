Reader
======

:mod:`ClimateGraph.reader`

Purpose
-------

A reader turns files on disk into an :class:`xarray.Dataset` in the layout of one
form (see :doc:`data`). Where a ``Source`` says *which* files and variables, the
reader handles *how this format and file layout is read*.

Each reader declares a ``topology``, which decides the form it reads into:
``RegularGrid`` → ``Grid``, ``PointSurface`` → ``Points``, ``Obs`` → ``Obs``. A
control file names readers alone (``reader: wrf``); the form follows.

:doc:`../configuration/datasets` lists the files each reader accepts.

The lifecycle
-------------

:meth:`~ClimateGraph.reader.Reader.read` is a template method. It walks a fixed
sequence of hooks and subclasses plug into the individual steps; no subclass
overrides ``read`` itself.

.. code-block:: text

   _resolve_paths      expand globs, download and cache remote paths
        ↓
   safe:   _open_many(paths)        xarray drives the per-file loop
   unsafe: per path:                the reader drives it
             _open_one
             _to_xarray
             _preprocess
           _join(pieces)
        ↓
   _postprocess        whole-dataset adjustments
        ↓
   _finalize           time offset, operations, reduce, optional save

The two load modes differ only in **who drives the per-file loop**. In ``safe``
mode xarray's ``open_mfdataset`` does it and calls the per-file hooks through its
``preprocess`` argument; in ``unsafe`` mode the reader loops itself and joins the
pieces. The same per-file hooks run either way. The names say nothing about safety
and will change.

``_finalize`` runs for every reader, whichever hooks a subclass overrode.

Before reading: file time spans
-------------------------------

:meth:`~ClimateGraph.reader.Reader.file_time_spans` returns the first and last time
each file holds, without reading its data. ``Source.files`` uses it to open only the
files that meet a plot's ``when``. ``wrf`` and ``chimere`` read it from the file
names; ``defaultgrid`` reads each file's time variable alone. A reader that cannot
tell cheaply returns None, and that file is read whatever period is asked for.

Options
-------

Each reader declares the options it takes as a nested ``Options`` model.
A source's ``read:`` is validated against it, so a misspelt option is an error
naming the reader.

.. code-block:: python

   class MobileCSVReader(Reader):
       class Options(Reader.Options):
           time_col: str = "time"
           lat_col: str | None = None
           lon_col: str | None = None
           start_col: str | None = None
           end_col: str | None = None

``Reader.Options`` holds what every reader takes: ``time_offset``, ``chunks``,
``open_engine``, ``rename``, ``load_mode``, ``save_to``.

ReadSpec
--------

:class:`~ClimateGraph.reader.reader.reader.ReadSpec` is the bundle of everything a
read needs: the paths, the variable declarations, the load mode, the engine, and an
``extras`` dict with the options and the source's ``reduce`` and station table.
``Source.ingest`` builds it.

It is passed to every hook, which keeps the hook signatures stable: a subclass that
needs a new piece of configuration reads it off the spec.

The reader families
-------------------

**Grid**: :class:`~ClimateGraph.reader.reader.regular_grid.default.DefaultRegularGridReader`
(``defaultgrid``) is the base; ``wrf`` and ``chimere`` specialise it for those model
outputs.

**Stations**: :class:`~ClimateGraph.reader.reader.point_surface.default.DefaultPointSurfaceReader`
(``defaultpointsurface``) is the base for NetCDF station data, with ``dmc`` and
``sinca`` as thin subclasses. ``CSVPointSurfaceReader`` extends it for tables, and
three layout readers extend *that*, differing only in how the files are arranged:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Reader
     - File layout
   * - ``station-per-file``
     - One file per station
   * - ``single-file``
     - One file holding every station
   * - ``variable-per-file``
     - One file per variable

The CSV readers need a station table (``sites:``) for the stations' coordinates,
since a table of values alone carries no geometry.

**Rows**: ``mobile-csv`` reads CSVs with one row per measurement, each with its time
and place, and optionally the period it covers.

Adding a reader
---------------

Subclass the closest reader, declare ``topology``, ``type_aliases`` and any
``Options``, and override only the hooks that differ:

.. code-block:: python

   class MyReader(DefaultRegularGridReader):
       topology = "RegularGrid"
       type_aliases = ["my-reader"]

       class Options(DefaultRegularGridReader.Options):
           level_name: str = "lev"

       @classmethod
       def _preprocess(cls, ds, spec):
           ...

Registration happens on class definition, and ``__init_subclass__`` enforces that
every reader declares a topology. The name becomes usable as ``reader:`` in a
control file at once.
