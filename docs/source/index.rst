ClimateGraph
============

**ClimateGraph** is a modular Python framework for **reading**, **transforming** and
**visualizing** **climate and environmental data**: model output on a grid, networks of
monitoring stations, and mobile measurements.

A single control file (YAML or JSON) declares *what data exists*, *which places and
periods to look at*, and *what to draw*. ClimateGraph reads only what the figures ask
for, brings the sources it compares to one support (a grid is sampled at the stations
or along a route), saves every step in a cache, and writes the figures out.

.. code-block:: yaml

   environment:
     output: ./results/run1

   variables:
     PM25: ug/m**3

   sources:
     STATIONS:
       reader: defaultpointsurface
       path: ./data/stations.nc
       vars: {PM25: "pm25 [ug/m**3]"}
     MODEL:
       reader: defaultgrid
       path: ./data/model.nc
       vars: {PM25: "pm25 [ug/m**3]"}

   plots:
     pm25_series:
       type: timeseries
       compare: [STATIONS, MODEL]
       when: 2021-06-01 .. 2021-06-10

.. code-block:: console

   $ ClimateGraph run config.yaml

.. image:: /_static/examples/timeseries.png
   :alt: Hourly PM2.5 from a station network and a model, over ten days
   :width: 100%

A control file like the one above is all it takes to get there. See
:doc:`examples` for one of each plot type, each with the configuration that
produced it.

.. toctree::
   :maxdepth: 2
   :caption: Getting started

   getting-started/installation
   getting-started/quickstart

.. toctree::
   :maxdepth: 2
   :caption: About ClimateGraph

   reference/control-file
   reference/datasets
   about/overview
   about/credits

.. toctree::
   :maxdepth: 2
   :caption: API

   api/index

.. toctree::
   :maxdepth: 2
   :caption: Examples

   examples
