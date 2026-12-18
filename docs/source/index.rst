ClimateGraph
============

**ClimateGraph** turns a short description of what you want to see into figures
that compare environmental datasets: model output on a grid, networks of monitoring
stations, and mobile measurements.

You write one control file, in YAML or JSON, that says *what data exists*, *which
places and periods to look at*, and *what to draw*. ClimateGraph works out the
rest: it reads only what the figures ask for, brings the sources it compares to one
support (a grid is sampled at the stations, or along a route), computes every step
once, keeps the results in a cache, and writes the figures out.


How it works
------------

.. container:: diagram

   .. raw:: html
      :file: _static/diagrams/pipeline.svg

The file is validated, then turned into a plan: a graph of steps, each with a key
computed from the configuration alone. Each source is read once, for the union of
what its plots ask for. Every small result is saved, so a second run opens no
source, and changing how a figure looks costs seconds. The rendering only draws:
every figure type is made of the same drawable layers. :doc:`architecture/index`
opens each step.


What it is for
--------------

- **Evaluating a model against monitoring networks.** WRF against the DMC weather
  stations, CHIMERE against the SINCA air-quality network: series, cycles, scatter
  plots and maps per station, per variable, per period.
- **Comparing a model with itself.** Two resolutions, two levels, two variables:
  the finer grid is averaged onto the coarser, or two layers of one source share
  the axes.
- **A mobile campaign against a model.** A sensor on a car or a satellite pixel:
  the model is sampled where and when each measurement was taken.
- **Many standard figures at once.** One file can describe hundreds of figures
  (``per: [site, var]``), and they are all computed from shared steps.
- **Redrawing quickly.** A decade of WRF against DMC took 11 min 24 s the first
  time, and 11 s the second, from the cache.


A minimal example
-----------------

One source, one variable, one figure:

.. literalinclude:: ../examples/configs/minimal.yaml
   :language: yaml
   :caption: docs/examples/configs/minimal.yaml

.. code-block:: console

   $ ClimateGraph run docs/examples/configs/minimal.yaml

.. image:: /_static/examples/minimal.jpg
   :alt: Hourly PM2.5 averaged over a station network, for two weeks
   :width: 60%

To compare with a model, add it to ``sources`` and to ``compare``.


A richer example
----------------

One file, seven figures: shared settings in ``plots.defaults``, a named selection
of stations, one figure per station, a map, composed layers and a polar rose.
``compare`` samples the model at the stations and blanks it wherever a station has
no value, so both lines average the same places at the same hours.

.. literalinclude:: ../examples/configs/showcase.yaml
   :language: yaml
   :caption: docs/examples/configs/showcase.yaml

.. list-table::
   :class: figure-grid
   :widths: 50 50

   * - .. image:: /_static/examples/showcase/per-station-1.png
          :alt: Daily PM2.5 at Pudahuel, observed and modelled
     - .. image:: /_static/examples/showcase/network.png
          :alt: The range of the station network, its mean, the model and the daily norm
   * - .. image:: /_static/examples/showcase/daily-cycle.png
          :alt: The mean daily cycle of PM2.5, observed and modelled
     - .. image:: /_static/examples/showcase/wind.png
          :alt: Modelled PM2.5 with the 10 m wind as arrows
   * - .. image:: /_static/examples/showcase/worst-day.png
          :alt: Stations drawn over the modelled field on the worst day
     - .. image:: /_static/examples/showcase/rose.png
          :alt: PM2.5 by wind direction and speed, as a polar rose

The data in both examples is synthetic, shaped like a winter in the Santiago basin.
:doc:`getting-started/examples` shows one example of every plot type and layer.


About the project
-----------------

ClimateGraph is developed under FONDECYT project 1231717, funded by ANID, Chile.
:doc:`home/about` has the credits, the data sources and the license;
:doc:`home/future-work` lists what comes next: a statistics module, interactive
plots, a graphical interface, unstructured grids, and satellites as observations.


.. toctree::
   :hidden:
   :caption: Home

   home/about
   home/future-work

.. toctree::
   :hidden:
   :caption: About ClimateGraph

   architecture/index
   configuration/index

.. toctree::
   :hidden:
   :caption: Getting started

   getting-started/installation
   getting-started/quickstart
   getting-started/examples

.. toctree::
   :hidden:
   :caption: API

   api/index
