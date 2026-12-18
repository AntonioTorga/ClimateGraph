Credits and about
=================

ClimateGraph was conceived under the umbrella of Fondecyt Project 1231717,
directed by Nicolas Huneeus.


About the project
-----------------

The project evaluates regional air-quality and weather models (WRF, CHIMERE)
against Chilean monitoring networks (DMC, SINCA). Every comparison used to be a
script that knew both datasets. ClimateGraph replaces those scripts with one
description of what to compare, and code that is written once per kind of data
rather than once per pair of datasets.

A first prototype drew each figure in its own loop, reading and resampling the
data inside it, so redrawing a legend could mean reading a decade of model output
again. The current code is a refactor of that prototype with a new architecture,
which separates describing, computing and drawing. A plan is built from the whole
file before anything is read; each step runs once and is saved. Control files
written for the prototype are translated with ``ClimateGraph migrate`` (see
:doc:`../configuration/migrating`).

This documentation describes the version that leads to the first public release.


Funding
-------

This project is funded by ANID (Agencia Nacional de Investigación y Desarrollo)
Chile, through the FONDECYT Regular project N° 1231717.


Authors
-------

- Antonio Andrés Torga Mellado:
  `antonio.torga@ug.uchile.cl <mailto:antonio.torga@ug.uchile.cl>`_,
  ORCID `0009-0002-0436-3039 <https://orcid.org/0009-0002-0436-3039>`_
- Nicolas Huneeus:
  `nhuneeus@uchile.cl <mailto:nhuneeus@uchile.cl>`_,
  ORCID `0000-0002-6214-5518 <https://orcid.org/0000-0002-6214-5518>`_

Data sources
------------

ClimateGraph has been used with the following models and monitoring networks. The
data itself is not distributed with the software, and remains the property of the
organizations that produce it.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Source
     - Description
   * - WRF
     - Weather Research and Forecasting model output
   * - CHIMERE
     - CHIMERE chemistry-transport model output
   * - DMC
     - Weather stations of the Dirección Meteorológica de Chile
   * - SINCA
     - Air-quality stations of the Sistema de Información Nacional de Calidad del
       Aire, Chile

:doc:`../configuration/datasets` describes the files accepted from each.

Built with
----------

ClimateGraph is built on the scientific Python stack, and would not be practical
without it:

`xarray <https://xarray.dev>`_ for labelled N-dimensional data ·
`pandas <https://pandas.pydata.org>`_ ·
`NumPy <https://numpy.org>`_ ·
`dask <https://www.dask.org>`_ for parallel and out-of-core computation ·
`matplotlib <https://matplotlib.org>`_ for rendering ·
`cartopy <https://scitools.org.uk/cartopy/>`_ for map projections ·
`pyresample <https://pyresample.readthedocs.io>`_ for spatial resampling ·
`regionmask <https://regionmask.readthedocs.io>`_ and
`geopandas <https://geopandas.org>`_ for region masking ·
`pint <https://pint.readthedocs.io>`_ for units ·
`Pydantic <https://docs.pydantic.dev>`_ for configuration validation ·
`Typer <https://typer.tiangolo.com>`_ for the command line interface.

License
-------

ClimateGraph is released under the MIT License. See the ``LICENSE`` file in the
repository.
