variables
=========

``variables`` is the catalog of what a plot can draw. It gives each variable the
unit it is drawn in, and says how it aggregates in time. Every variable a plot
draws must be listed here.

.. code-block:: yaml

   variables:
     Temperatura: degC                      # the unit it is drawn in
     Precip: {unit: mm, aggregate: sum}     # summed, not averaged, in any time aggregation
     Presion:                               # empty: drawn in its native unit


One name, two units
-------------------

A variable has two units:

- **The native unit** is each source's own, written in the source:
  ``Temperatura: T2 [K]`` in WRF, ``Temperatura: temperatura [degC]`` in DMC. It
  says what the data comes in.
- **The display unit** is one, written here.

``Temperatura`` is the **canonical name**: the same in every source, whatever each
file calls it (``T2``, ``temperatura``). That is how WRF and DMC are compared by
name.

Variables a source declares but the catalog does not list (``U10`` and ``V10``,
read to compute a wind speed) are auxiliary: they are read, but never drawn.


What the catalog decides
------------------------

- **What can be drawn.** A plot that asks for a variable missing here is an
  error. That catches typos.
- **What a plot without** ``vars`` **draws**: the catalog variables that every
  source it compares declares.
- **The unit everything is converted to.** Each source is converted from its
  native unit with `pint <https://pint.readthedocs.io/>`_ before sources are
  compared, so a comparison never subtracts kelvin from degrees. A source with no
  native unit is left as it is, with a warning.
- **How a variable aggregates in time.** ``aggregate`` (``mean``, ``sum``, ``min``,
  ``max``; default ``mean``) applies to any ``timestep`` and to a row's period: rain
  is summed in every plot without repeating it.

A plot may draw a variable in another unit: ``vars: {Temperatura: K}``.

If two compared sources declare different native units and the catalog gives
none, the file is refused and asks for one here.


Units
-----

Units are pint units, validated when the file is read. ``ppb`` and ``ppm`` are
defined too. ``ug/m3`` is not understood: write ``ug/m**3``.
