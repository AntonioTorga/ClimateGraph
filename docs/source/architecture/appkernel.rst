AppKernel
=========

:mod:`ClimateGraph.appkernel`

Purpose
-------

:class:`~ClimateGraph.appkernel.AppKernel` runs a control file. It sets up what a
run depends on (logging, the dask cluster) and calls, in order, the modules that
plan, compute and draw. Nothing here knows how to read a file or draw a figure.

The run loop
------------

:meth:`~ClimateGraph.appkernel.AppKernel.run` is the main loop:

.. code-block:: text

   load_config(path)            read the file and its extends, validate it
        ↓
   _configure_logging()         environment.log, raised by --debug / --verbose
        ↓
   build(cfg)                   plan: figures, layers, the graph of steps
   Cache.of(plan)               the cache folder, or None with cache: false
   describe(plan)               the plan, logged before anything is read
        ↓
   with _dask_client():         a cluster only if workers is set and mode is not graph
        execute(plan, cache)    the steps the figures need, once, in order
        assemble(plan, results) each figure's layers, with per: site opened
        render(figure, cfg)     one file per figure, plot by plot

``mode`` selects the verb:

.. list-table::
   :header-rows: 1
   :widths: 15 85

   * - Mode
     - Does
   * - ``run``
     - Loads what the cache holds, computes the rest, saves it, and draws.
   * - ``process``
     - Stops after ``execute``: every step computed and saved, no figure drawn.
   * - ``graph``
     - Runs ``execute`` with ``only_cache``: a step that is not saved raises
       :class:`~ClimateGraph.products.cache.CacheMiss` instead of being computed.
       Starts no cluster.

``force`` makes ``execute`` ignore the cache and rewrite it.

The log reports the plan first, then the time the data took, then each plot with
its number of figures and how long they took to draw. The data is ready before
the first plot draws, so no plot carries the whole read.

The cluster
-----------

``environment.workers`` starts a ``dask.distributed.LocalCluster`` with that many
worker processes and one thread each. libnetcdf is not thread-safe: reads
serialise behind a lock held per process, so threads would queue on it while
processes read in parallel. With no ``workers``, everything runs in one process.
