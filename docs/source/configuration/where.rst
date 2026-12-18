where
=====

``where`` names places, so plots can ask for them. It only selects: it keeps fewer
stations, rows or cells, and never changes where sources meet (that is
``compare``'s job, in :doc:`plots`).

.. code-block:: yaml

   where:
     prueba: {sites: [330020, 330030]}                 # stations, by key or by id
     rm: {sites: {region: 13}}                         # stations, by a column of the table
     centro-sur: {sites: {Region: [M, V, VI]}}         # a column, any of several values
     santiago: {polygon: [[-70.9, -33.3], [-70.4, -33.3], [-70.4, -33.7], [-70.9, -33.7]]}
     comunas: {shapefile: {path: comunas.shp, field: NOM_COM, value: [Santiago, Maipú]}}
     en-wrf: {clip_to: WRF}                            # inside the footprint of a grid source
     rm-en-wrf: {sites: {region: 13}, clip_to: WRF}    # both at once


Keys
----

.. list-table::
   :header-rows: 1
   :widths: 14 86

   * - Key
     - Keeps
   * - ``sites``
     - Stations. A list names them by ``key`` or ``id``. A mapping filters on the
       columns of the station table (a list of values keeps any of them).
   * - ``polygon``
     - What falls inside a polygon of ``[lon, lat]`` vertices.
   * - ``shapefile``
     - What falls inside the regions of a shapefile whose ``field`` has ``value``
       (one value or a list).
   * - ``clip_to``
     - What falls inside the footprint of a grid source, cell by cell: a station
       inside the grid's lat/lon box but outside the grid itself is dropped.

An entry needs at least one key. With several keys, a place must meet all of them.


How a selection acts
--------------------

- On **stations and rows**, a selection drops what is outside. On a **grid**, it
  masks cells: they keep their places, with no value. ``sites`` does not touch a
  grid.
- ``sites`` acts on the stations of the plot. With two networks in a plot, each is
  filtered with its own table. A column one network's table lacks is an error
  that names that table.
- A ``where`` naming stations is what keeps a run with CSV networks small: only
  their files are opened.

A plot uses a selection by name, ``where: prueba``. A list,
``where: [rm, santiago]``, opens one figure per selection.
