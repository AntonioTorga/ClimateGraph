Config
======

:mod:`ClimateGraph.config`

Purpose
-------

The control file, as a set of Pydantic models: one per block, and
:class:`~ClimateGraph.config.model.ConfigFile` for the whole file and the checks that
span blocks. The models hold what the user wrote: names, paths, unit strings,
periods as text. Nothing is read and no engine object is built here.

:doc:`../configuration/index` documents every field.

Loading
-------

:func:`~ClimateGraph.config.load.load_config` reads a file and returns a
``ConfigFile``:

.. code-block:: text

   read_file(path)              YAML or JSON into a dict
        ↓
   load_raw(path)               the file it extends first, then this one over it
                                (deep_merge: mappings merge, the rest replaces);
                                relative paths made absolute against each file;
                                top-level keys starting with "." dropped
        ↓
   apply_plot_defaults(data)    plots.defaults merged under every plot, then removed
        ↓
   validate(data)               ConfigFile.model_validate; every error collected
        ↓
   ConfigError                  one line per problem, each with its path in the file

Every model sets ``extra="forbid"``. An unknown key is an error, with its full path
(``plots.mensual.timestep``) and, for a key of the prototype, what replaced it (``time`` →
``when``). A matplotlib key written at plot level points to ``style:``.

The blocks
----------

.. list-table::
   :header-rows: 1
   :widths: 25 30 45

   * - Block
     - Model
     - Holds
   * - ``environment``
     - :class:`~ClimateGraph.config.environment.EnvironmentConfig`
     - output folder, log level, workers, cache folder, figure defaults
   * - ``variables``
     - :class:`~ClimateGraph.config.variables.VariableConfig`
     - each variable's display unit and how it aggregates in time
   * - ``sources``
     - :class:`~ClimateGraph.config.sources.SourceConfig`
     - reader, path, ``vars``, ``reduce``, ``sites``, ``read`` options, or ``points``
   * - ``where``
     - :class:`~ClimateGraph.config.selection.WhereConfig`
     - ``sites``, ``polygon``, ``shapefile``, ``clip_to``
   * - ``plots``
     - one model per type in :mod:`ClimateGraph.config.plots`
     - what to draw; a discriminated union on ``type``

A source's ``read:`` is validated against its reader's own ``Options`` model, so each
reader declares the options it takes (see :doc:`reader`). The layers and decorations
of a ``custom`` plot are validated against the config models the primitives and
decorators declare (see :doc:`registry`).

Checks across blocks
--------------------

``ConfigFile`` validates what no single block can:

- every source, selection and ``clip_to`` a plot names exists;
- ``spatial-overlay`` takes ``[grid, stations]``; ``per: site`` and a ``where`` with
  ``sites`` need a station source in the plot;
- every plotted variable is in ``variables:`` and in each source that draws it;
- compared sources meet in one unit;
- a variable with ``aggregate: sum``, compared between stations and instant rows,
  is an error (the total would depend on ``match.dt``).

Checks that read the disk
-------------------------

:mod:`ClimateGraph.config.check` holds what ``ClimateGraph check`` adds:
:func:`~ClimateGraph.config.check.check_files` (paths match files; station tables
can be read and name each station once; shapefiles can be read and have the column
asked for; every station a ``where`` names is found, at most once per table, with
close names suggested; filter columns exist in each network's table) and :func:`~ClimateGraph.config.check.figure_count`
(how many figures each plot writes). It reads station tables, not data.

Migrating from the prototype
----------------------------

:func:`~ClimateGraph.config.migrate.migrate` translates a parsed prototype file
into a current dict and returns a :class:`~ClimateGraph.config.migrate.Migration` with the warnings:
everything whose meaning changed or that was dropped. What cannot be expressed raises
:class:`~ClimateGraph.config.migrate.MigrationError` with the full list.

The translation keeps the figures: the tests check that every prototype file they keep
migrates, validates, and opens the same number of figures of the same types.
