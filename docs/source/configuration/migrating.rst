Migrating from the prototype
============================

The first prototype of ClimateGraph used another control file format. A file in that
format (one with ``analysis:`` at the top) fails with a message pointing to
``migrate``, which translates it. The messages of the command call the prototype's
format *v1* and the current one *v2*.

.. code-block:: console

   $ ClimateGraph migrate old.yaml -o new.yaml     # --cwd DIR if old.yaml ran from another folder

``migrate`` writes the new file, never overwriting one, and lists as warnings
everything it changed in meaning or dropped. What cannot be translated is listed,
and the command fails.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Prototype
     - Now
   * - ``analysis: {output_path, workers, debug}``
     - ``environment: {output, workers, log}``
   * - ``data:``
     - ``sources:``
   * - ``topology:``
     - nothing: the reader implies it
   * - ``metadata``, ``station_key``, ``station_name``
     - ``sites: {table, key, id}``
   * - a list of station files
     - ``path: .../{site}.csv`` and a ``where``
   * - the ``vars`` of each plot, with units
     - the native unit in the source, the display unit in ``variables:``; a plot
       with another unit keeps a ``vars`` override
   * - ``domains:`` (``attr``, ``polygon``, ``shapefile``)
     - ``where:``
   * - ``resample_to``, ``radius_of_influence``
     - ``compare``, and ``match: {onto, radius}``
   * - ``one_for_each: true``
     - ``per: [site]``
   * - ``time:``
     - ``when:``
   * - ``dim_reduce: {z: {method: isel, value: 0}}``
     - ``reduce: {z: {isel: 0}}``
   * - ``data:`` on a map; ``base`` and ``superposed``
     - ``source:``; ``sources: [grid, stations]``
   * - ``subplots:``, ``dataset:`` in ``custom``
     - ``layers:``, ``source:``
   * - matplotlib keys at plot level
     - ``style:``
   * - ``reduction_method``
     - dropped (it was always ``mean``)

What ``migrate`` also takes care of:

- It writes ``match.radius`` where the prototype used its 50 km default; the
  default now comes from the grid's cell size.
- A prototype comparison without ``resample_to`` averaged each source over its own
  places. It is written as ``match: {support: own}``, with a warning.
- Relative paths are rewritten to point to the same files from the new file.
- What every plot shares moves to ``plots.defaults`` and ``environment.figure``.
- If two plots asked for different units of one variable, the more common goes to
  ``variables:`` and each other plot asks for its own (``vars: {Temperatura: K}``).

A key of the prototype written in a current file is an error that names its replacement:
``plots.serie.time: Extra inputs are not permitted (in v2: when)``.
