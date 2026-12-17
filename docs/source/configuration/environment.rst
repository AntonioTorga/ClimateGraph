environment and extends
=======================

``environment`` says where the figures go and how the run behaves: how much it
logs, how many processes it uses, where it keeps its cache. ``extends`` lets a
file build on another one, changing only what differs.


environment
-----------

.. code-block:: yaml

   environment:
     output: ./results/run1             # required; figures land in output/<plot name>/
     log: info
     workers: 16
     cache: ./cache
     figure: {format: png, dpi: 200}

.. list-table::
   :header-rows: 1
   :widths: 16 44 40

   * - Key
     - Values
     - Default
   * - ``output``
     - a folder, relative to this file
     - required
   * - ``log``
     - ``quiet``, ``info``, ``verbose``, ``debug``
     - ``info``
   * - ``workers``
     - a whole number ≥ 1: starts a local dask cluster with that many processes
     - no cluster, one process
   * - ``cache``
     - a folder, or ``false`` to save nothing
     - ``<output>/cache``
   * - ``figure``
     - ``{format, dpi}`` for every figure; a plot's ``style`` wins
     - ``jpg``, 400

``--verbose`` and ``--debug`` on the command line raise ``log`` for one run.

What the cache keeps, and when a saved step is still valid, is described in
:doc:`../architecture/products`. In short: a second run of the same file opens no
source, and changing only how figures look costs seconds.


extends
-------

A file can build on another and override only what changes: the same analysis
for another period, another radius or another output folder, without copying the
file.

.. code-block:: text

   common.yaml                 sources, variables, stations
   ├── chimere-dmc-2018.yaml   + three plots
   │   ├── winter.yaml         another period
   │   └── radius-20km.yaml    another radius, the same cache
   └── july-maps.yaml          a sibling, without those plots

``winter.yaml``, in full:

.. code-block:: yaml

   extends: chimere-dmc-2018.yaml
   environment:
     output: ../results/winter
   plots:
     defaults:
       when: 2018-06 .. 2018-08

The rules:

1. ``extends`` is relative to the file that writes it, and chains: a child also
   inherits what its parent inherited.
2. **Mappings merge** key by key, at any depth. **Lists and single values
   replace**: ``where: {prueba: {sites: [340031]}}`` replaces the parent's list of
   sites; it does not add to it.
3. The chain of files is merged first. Then ``plots.defaults`` goes under every plot.
4. **Paths** stay relative to the file that writes them: ``../results/2018`` means
   the same from any child in the same folder.
5. A file that is only inherited need not be complete: ``common.yaml`` has no
   ``output`` and no plots.
6. A cycle of ``extends`` is an error that shows the whole chain.

A file extends at most one other.

Because each run is described by one file, the cache knows what changed between
two files of the same family. With ``radius-20km.yaml``, the stations come from the
2018 cache and only the model is sampled again.
