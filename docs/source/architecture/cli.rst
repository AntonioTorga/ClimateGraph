Command line interface
======================

:mod:`ClimateGraph.cli`

Purpose
-------

The CLI exposes ClimateGraph's verbs. Each takes a control file and is a thin call
into :class:`~ClimateGraph.appkernel.AppKernel` or :mod:`ClimateGraph.config`.

Commands
--------

.. list-table::
   :header-rows: 1
   :widths: 22 78

   * - Command
     - Does
   * - ``check FILE``
     - Validates every key, checks the files and station tables it names, and counts
       the figures each plot writes. Reads no data. ``--plan`` also prints the steps,
       what each source reads, and which steps the cache holds.
   * - ``run FILE``
     - Computes what the cache lacks, then draws every figure.
   * - ``process FILE``
     - Computes and saves every step, and draws nothing.
   * - ``graph FILE``
     - Draws from the cache alone. Never reads a source; fails, naming what is missing,
       if a step is not saved.
   * - ``migrate FILE``
     - Translates a control file of the prototype. ``-o`` writes it to a file, never over an
       existing one (default: standard output); ``--cwd`` is the folder the old file ran from, for its
       relative paths.
   * - ``version``
     - Prints the package version.

``run`` and ``process`` take ``--force``, which computes every step again and
rewrites the cache. ``run``, ``process`` and ``graph`` take ``--debug`` and
``--verbose``.

.. code-block:: console

   $ ClimateGraph check config.yaml --plan
   $ ClimateGraph run config.yaml
   $ ClimateGraph graph config.yaml          # after changing only how figures look
   $ ClimateGraph migrate old.yaml -o new.yaml

Errors in the control file are printed one per line, each with where it is, and the
command exits with status 1.

Keep in mind
------------

The flags only raise the log level
   ``--debug`` and ``--verbose`` are ORed with ``environment.log``. They cannot make
   a run quieter than the file asks.

A prototype file is refused
   A file with ``analysis:`` instead of ``environment:`` fails, pointing to
   ``migrate``. Only ``migrate`` reads that format.
