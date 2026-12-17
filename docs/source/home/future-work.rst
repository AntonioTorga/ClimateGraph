Future work
===========

What comes next, roughly in order of how much it would change what ClimateGraph can
do. ``ROADMAP.md`` in the repository keeps the working list, with code references.


Planned
-------

- **A statistics module.** A ``statistics:`` block beside ``plots:``, planned the same
  way: bias, RMSE, correlation and the like, per station, variable and period, from
  the same shared and cached steps the figures use, written as tables.
- **Interactive plots.** The figures are drawn from data already reduced to what
  they show, so the same ``FigureData`` could feed an interactive backend: zoom,
  hover values, toggling sources.
- **A graphical interface.** A way to build and check a control file without writing
  YAML: pick sources, places and plots, see the number of figures and the plan,
  then run.
- **Unstructured grids.** Models on triangular or hexagonal meshes (ICON, MPAS) as a
  form beside ``Grid``, with the same operators: sampling at stations and rows,
  regridding, masking.
- **Satellites as observations.** Swaths from TROPOMI and MAIAC as ``Obs`` sources,
  with the column operator (the model integrated in the vertical with the
  retrieval's averaging kernel) and an index of granules, so only the overpasses a
  plot asks for are opened.
- **custom as the only engine.** ``timeseries`` is already a preset of ``series``
  layers. ``timecycle`` and the maps draw with primitives around their own axes
  set-up, and ``scatter`` still draws by itself. Once ``layers`` can do all of it,
  every named type becomes a preset.
- **Comparing rows with rows.** Two ``Obs`` sources, such as two campaigns or a
  campaign and a satellite, cannot be compared yet.
- **Time zones.** A source's time zone, so a network in local time and a model in
  UTC meet without a fixed ``time_offset``, which cannot follow daylight saving time.
- **Map projections** other than PlateCarree.
- **Smaller conveniences:** ``when`` by season or hour of the day; overriding a key
  from the command line (``--set``); cleaning old cache files (``cache clean``).


Current limitations
-------------------

- **Rows are compared, not combined.** Rows can be the support of a comparison,
  but they cannot be aggregated in time (a ``timestep``) without first being
  binned onto a grid, and ``per: site`` does not apply to them.
- **Station CSVs are read whole.** The CSV readers have no time index, so every
  station file opened is read entirely, all years and columns. A ``where`` that
  names stations keeps a run small.
- **NetCDF station files name stations as the file does.** A file that numbers its
  stations gives figures named by number.
- **The map colour scale spans the whole grid**, not only what ``bbox`` shows.
- **No geographic axes in custom plots.** Their layers draw on plain axes; maps need
  ``spatial-map`` or ``spatial-overlay``.
