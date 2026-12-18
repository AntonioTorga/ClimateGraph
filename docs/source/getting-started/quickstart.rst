Quickstart
==========

Everything ClimateGraph does is driven by one control file. This page walks the
smallest useful one, then extends it to compare a model with stations.

A minimal control file
----------------------

Four blocks: where output goes, which variables exist, what data to read, what to draw.

.. code-block:: yaml

   environment:
     output: ./results/quickstart      # relative to this file

   variables:
     PM25: ug/m**3                     # the unit PM25 is drawn in

   sources:
     CHIM:
       reader: chimere
       path: ./data/chim_*_fdcyt.nc
       vars:
         PM25: PM25 [ug/m**3]          # file variable [its unit]

   plots:
     map:
       type: spatial-map
       source: CHIM
       when: 2021-06

- ``environment.output`` is the only required setting in its block.
- ``variables`` lists every variable a plot may draw, with the unit it is drawn in.
- ``sources`` maps a **name you choose** (``CHIM``) to a dataset. ``reader`` says
  how to read it, and from that, what form it takes: a grid, stations or rows.
  ``path`` is a glob, a list of globs, or one path. ``vars`` maps your names to the
  file's variables and their units.
- ``plots`` maps a **name you choose** (``map``) to a figure, referring to the
  source by the name you gave it. ``when: 2021-06`` is all of June 2021.

Check it, then run it
---------------------

.. code-block:: console

   $ ClimateGraph check config.yaml
   $ ClimateGraph run config.yaml

``check`` validates every key and counts the figures without reading any data.
A misspelt key is an error naming where it is (``plots.map.sorce``).

Figures are written to ``output/<plot name>/``, here ``./results/quickstart/map/``.
Every step is saved in ``output/cache``. A second ``run`` draws from the cache
without opening the model files, so changing a title or a colour map costs seconds.

For more detail on what the run does:

.. code-block:: console

   $ ClimateGraph run config.yaml --verbose

Comparing a model with stations
-------------------------------

Add a station network and a plot that compares the two:

.. code-block:: yaml

   sources:
     SINCA:
       reader: station-per-file
       path: ./data/sinca/{site}.csv      # one file per station
       sites:
         table: ./data/sinca/stations.csv
         key: station                     # the column matching the file names
         id: name                         # the column naming each station
       vars:
         PM25: PM25 [ug/m**3]

   where:
     centro: {sites: [Parque O'Higgins, Cerrillos, 190]}   # by name or by key

   plots:
     comparison:
       type: timeseries
       compare: [SINCA, CHIM]
       where: centro
       when: 2021-06-01 .. 2021-06-30

``compare`` brings both sources to one support. Here that is the stations: the
model is sampled at each of them, and wherever a station has no value the model is
blanked too. Both lines then cover the same places and hours.

``where: centro`` keeps three stations. Only their three files are opened.

To get one figure per station, add ``per: [site]``.

Where to go next
----------------

- :doc:`../configuration/index`: what a control file defines, and every option of every block.
- :doc:`../configuration/datasets`: the files each reader accepts and what reading them costs.
- :doc:`examples`: one figure of each plot type and layer, with its control file.
- :doc:`../architecture/index`: how the pieces fit together internally.
