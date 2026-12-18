Examples
========

One example per plot type, then one per kind of layer and decoration. Each figure
below was produced by running the control file shown beneath it; nothing is
hand-drawn or touched up afterwards.

The data is synthetic. It is shaped like winter air quality over the Santiago
basin (a two-peaked daily cycle, cleaner weekends, pollution pooling in the low
western side of the valley), but the numbers are invented. Real data would make
these prettier and no clearer.

Running them yourself
---------------------

The datasets are small and live in the repository, so the examples work straight
from a clone. From the repository root:

.. code-block:: console

   $ python docs/examples/make_data.py                     # only needed once
   $ ClimateGraph run docs/examples/configs/timeseries.yaml

Figures land in ``docs/examples/output/<plot name>/``. To rebuild every figure on
this page at once:

.. code-block:: console

   $ python docs/examples/generate_figures.py

Timeseries
----------

Two sources over time, one line each. ``compare`` puts them on one support: the
model is sampled at the stations, and blanked wherever a station has no value. Both
lines average the same places at the same hours, and the model reads slightly low.

.. image:: /_static/examples/timeseries.png
   :alt: Hourly PM2.5 for stations and model over ten days
   :width: 100%

.. literalinclude:: ../../examples/configs/timeseries.yaml
   :language: yaml
   :caption: docs/examples/configs/timeseries.yaml

Time cycle
----------

The average day, built by grouping every timestamp into its hour bucket. The
first source listed is the reference and gets a standard-deviation band; the
rest are drawn as plain lines.

This example sets ``match: {support: own}``: each source is averaged over its own
places, the station network against the whole grid, and the figure says it is not
co-sampled. Here the model sits above the observations, because the grid covers
the polluted western side of the basin, where there are no stations. The
co-sampled timeseries above shows the opposite. Comparing a grid mean with a
station mean compares two different things.

.. image:: /_static/examples/timecycle.png
   :alt: Mean diurnal cycle of PM2.5 with a standard deviation band
   :width: 100%

.. literalinclude:: ../../examples/configs/timecycle.yaml
   :language: yaml
   :caption: docs/examples/configs/timecycle.yaml

Scatter
-------

Value against value for exactly two sources, with the one-to-one line for
reference. The first source in ``compare`` goes on the x axis.

The model is sampled at the stations, as in the timeseries, here with a search
radius of 50 km. Each point is one station at one hour.

.. image:: /_static/examples/scatter.png
   :alt: Modelled against observed PM2.5 with a one-to-one line
   :width: 70%
   :align: center

.. literalinclude:: ../../examples/configs/scatter.yaml
   :language: yaml
   :caption: docs/examples/configs/scatter.yaml

Spatial map
-----------

A single source on a map. A grid is drawn with filled contours; stations or
mobile measurements would be drawn as coloured points from the same configuration.

.. image:: /_static/examples/spatial-map.png
   :alt: Map of modelled PM2.5 across the domain
   :width: 75%
   :align: center

.. literalinclude:: ../../examples/configs/spatial-map.yaml
   :language: yaml
   :caption: docs/examples/configs/spatial-map.yaml

Spatial overlay
---------------

A gridded field with station observations drawn on top, sharing one colour
scale, so model and measurement can be read against each other directly.
``drop_nans`` removes stations with no observation in the window, so empty sites
neither draw nor stretch the extent.

.. image:: /_static/examples/spatial-overlay.png
   :alt: Station observations drawn over the modelled PM2.5 field
   :width: 75%
   :align: center

.. literalinclude:: ../../examples/configs/spatial-overlay.yaml
   :language: yaml
   :caption: docs/examples/configs/spatial-overlay.yaml

Custom composition
------------------

Instead of picking a plot type, describe the figure. Each entry under
``layers`` is a primitive drawn onto shared axes, ``source`` names the data it
draws, and ``x`` names the coordinate that goes on the horizontal axis. Everything
not on an axis is reduced away.

This example composes two line series, but the same mechanism overlays filled
contours and scattered points, and the axes can be any coordinate rather than
always time.

.. image:: /_static/examples/custom.png
   :alt: Two line series composed onto shared axes
   :width: 100%

.. literalinclude:: ../../examples/configs/custom.yaml
   :language: yaml
   :caption: docs/examples/configs/custom.yaml

Bands
-----

A ``band`` fills between two edges. Its edges are either a spread of one source
(``spread: std`` or ``minmax``), or two variables, possibly of two sources
(``lower`` and ``upper``).

.. image:: /_static/examples/band/spread-band.png
   :alt: The spread of the station network as two bands, with the network mean
   :width: 100%

.. image:: /_static/examples/band/across-sources.png
   :alt: A band between the observed and the modelled series
   :width: 100%

.. literalinclude:: ../../examples/configs/band.yaml
   :language: yaml
   :caption: docs/examples/configs/band.yaml

Reference lines
---------------

Decorations are drawn over the layers. ``at`` is a number written down, or a
statistic of the data (``mean``, ``p95``, ``argmax``…), one line per value.

.. image:: /_static/examples/reference-lines.png
   :alt: Observed PM2.5 with the daily norm, its mean and 95th percentile, and its peak
   :width: 100%

.. literalinclude:: ../../examples/configs/reference-lines.yaml
   :language: yaml
   :caption: docs/examples/configs/reference-lines.yaml

Fields: raster and contours
---------------------------

``x`` and ``y`` can be any coordinate, here the 2-D longitude and latitude of the
grid. ``raster`` draws every cell as it is; ``contour`` draws lines over it.

.. image:: /_static/examples/raster-contour.png
   :alt: Modelled PM2.5 cell by cell, with contour lines
   :width: 75%
   :align: center

.. literalinclude:: ../../examples/configs/raster-contour.yaml
   :language: yaml
   :caption: docs/examples/configs/raster-contour.yaml

Gradient
--------

The direction in which a field climbs, as arrows, over the field itself.

.. image:: /_static/examples/gradient.png
   :alt: Filled contours of PM2.5 with arrows pointing up its gradient
   :width: 75%
   :align: center

.. literalinclude:: ../../examples/configs/gradient.yaml
   :language: yaml
   :caption: docs/examples/configs/gradient.yaml

Arrows
------

A vector field from two variables, ``u`` and ``v`` (or ``speed`` and ``direction``).

.. image:: /_static/examples/arrows.png
   :alt: Filled contours of PM2.5 with the 10 m wind as arrows
   :width: 75%
   :align: center

.. literalinclude:: ../../examples/configs/arrows.yaml
   :language: yaml
   :caption: docs/examples/configs/arrows.yaml

Polar axes
----------

``projection: polar`` wraps the horizontal axis into a circle. ``angular: {cycle:
hour}`` turns time into the hour of the day; ``angular: {period: 360}`` takes the
angle from a variable, as a ``rose`` does with the wind direction.

.. list-table::
   :class: figure-grid
   :widths: 33 33 34

   * - .. image:: /_static/examples/polar/daily-clock.png
          :alt: PM2.5 by hour of day on a clock
     - .. image:: /_static/examples/polar/weekly-clock.png
          :alt: PM2.5 by day of week on a clock
     - .. image:: /_static/examples/polar/pollution-rose.png
          :alt: PM2.5 by wind direction and speed

.. literalinclude:: ../../examples/configs/polar.yaml
   :language: yaml
   :caption: docs/examples/configs/polar.yaml
