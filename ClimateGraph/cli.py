"""Command line interface.
Exposes the main ClimateGraph reading->processing->plotting routine through the command line, and a version check useful for installation check.
Now the only existing option is creating a configuration file and passing it through the Run command.
"""

from importlib.metadata import version as _package_version
from pathlib import Path
from typing import Annotated

import typer

from ClimateGraph.appkernel import AppKernel
from ClimateGraph.config import ConfigError, is_v2, load_config, load_raw
from ClimateGraph.config.check import check_files, figure_count
from ClimateGraph.config.migrate import MigrationError, migrate_file
from ClimateGraph.products import build, describe
from ClimateGraph.products.cache import Cache, CacheMiss

app = typer.Typer(
    name="ClimateGraph",
    help="ClimateGraph Command Line Interface",
    pretty_exceptions_enable=False,
)

ControlFile = Annotated[
    Path,
    typer.Argument(
        exists=True,
        dir_okay=False,
        file_okay=True,
        resolve_path=True,
        help="File configuring the analysis run.",
    ),
]
Debug = Annotated[
    bool,
    typer.Option(
        "--debug",
        help="Force DEBUG-level logging, all of it on stdout. ORed with the control file's debug setting.",
    ),
]
Verbose = Annotated[
    bool,
    typer.Option(
        "--verbose",
        "-v",
        help="Per-stage detail on stdout, warnings and errors on stderr. ORed with the control file's verbose setting.",
    ),
]
Force = Annotated[
    bool,
    typer.Option(
        "--force",
        help="v2 only: compute every step again, ignoring and rewriting the cache.",
    ),
]


def _run_v2(control_file: Path, mode: str, debug: bool, verbose: bool, force: bool):
    """Run a v2 file in one mode, turning a bad file or a missing cache into a message."""
    try:
        AppKernel().run_v2(
            control_file,
            debug_override=debug,
            verbose_override=verbose,
            mode=mode,
            force=force,
        )
    except (ConfigError, CacheMiss) as err:
        typer.echo(f"{control_file}:\n{err}", err=True)
        raise typer.Exit(1) from None


def _require_v2(control_file: Path, command: str) -> None:
    if not is_v2(load_raw(control_file)):
        typer.echo(
            f"{control_file}: `{command}` takes a v2 control file; "
            "translate this one with `ClimateGraph migrate`.",
            err=True,
        )
        raise typer.Exit(1)


@app.command()
def run(
    control_file: ControlFile,
    debug: Debug = False,
    verbose: Verbose = False,
    force: Force = False,
):
    """Run the ClimateGraph routine with a control file.

    A v2 file computes what the cache lacks, saves it, and draws every
    figure; a v1 file runs the old engine.

    Parameters
    ----------
    control_file : Path
        Path to the control file (``.yaml``, ``.yml`` or ``.json``) describing
        the analysis. Typer checks that it exists and is a file, and resolves it
        to an absolute path, before this function runs.
    debug : bool, optional
        Force DEBUG-level logging on ClimateGraph's own logger, with every
        record on stdout. If either the config states debug mode or this flag
        is on, debug mode is on.
    verbose : bool, optional
        Per-stage detail on stdout, keeping warnings and errors on stderr.
        ORed with the control file the same way. Implied by ``--debug``.
    force : bool, optional
        v2 only: compute every step again, ignoring and rewriting the cache.
    """
    if is_v2(load_raw(control_file)):
        _run_v2(control_file, "run", debug, verbose, force)
        return
    if force:
        typer.echo("--force applies to v2 files only; ignored.", err=True)
    AppKernel().run(control_file, debug_override=debug, verbose_override=verbose)


@app.command()
def process(
    control_file: ControlFile,
    debug: Debug = False,
    verbose: Verbose = False,
    force: Force = False,
):
    """Compute and save every step a v2 file needs, without drawing."""
    _require_v2(control_file, "process")
    _run_v2(control_file, "process", debug, verbose, force)


@app.command()
def graph(
    control_file: ControlFile,
    debug: Debug = False,
    verbose: Verbose = False,
):
    """Draw a v2 file's figures from the cache alone; reads no source."""
    _require_v2(control_file, "graph")
    _run_v2(control_file, "graph", debug, verbose, False)


@app.command()
def check(
    control_file: Annotated[
        Path,
        typer.Argument(
            exists=True, dir_okay=False, resolve_path=True, help="A v2 control file."
        ),
    ],
    plan: Annotated[
        bool,
        typer.Option(
            "--plan",
            help="Also print the steps a run would take and what each source would read.",
        ),
    ] = False,
):
    """Validate a v2 control file and the files it names, and count its figures. Reads no data."""
    try:
        cfg = load_config(control_file)
    except ConfigError as err:
        typer.echo(f"{control_file}:\n{err}", err=True)
        raise typer.Exit(1) from None
    issues = check_files(cfg)
    typer.echo(f"{control_file}: valid v2 control file.")
    typer.echo("Sources:")
    for name, source in cfg.sources.items():
        typer.echo(f"  {name:<20} {source.reader or 'points':<20} {source.form}")
    total, unknown = 0, False
    typer.echo("Plots:")
    for name, plot in cfg.plots.items():
        count = figure_count(cfg, plot)
        unknown |= count is None
        total += count or 0
        shown = "?" if count is None else str(count)
        typer.echo(f"  {name:<20} {plot.type:<20} {shown} figure(s)")
    prefix = "at least " if unknown else ""
    typer.echo(f"Total: {prefix}{total} figure(s) -> {cfg.environment.output}")
    for issue in issues:
        typer.echo(str(issue), err=True)
    if any(issue.level == "error" for issue in issues):
        raise typer.Exit(1)
    if plan:
        built = build(cfg)
        for line in describe(built, Cache.of(built)):
            typer.echo(line)


@app.command()
def migrate(
    control_file: Annotated[
        Path,
        typer.Argument(
            exists=True, dir_okay=False, resolve_path=True, help="A v1 control file."
        ),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output", "-o", help="Write the v2 file here instead of to stdout."
        ),
    ] = None,
    cwd: Annotated[
        Path | None,
        typer.Option(
            help="Folder the v1 file runs from; its relative paths are relative to it. Defaults to the current folder."
        ),
    ] = None,
):
    """Translate a v1 control file into v2."""
    if output is not None and output.exists():
        typer.echo(f"{output} exists; not overwriting it.", err=True)
        raise typer.Exit(1)
    dest = output.resolve().parent if output is not None else control_file.parent
    try:
        result = migrate_file(control_file, cwd=cwd, dest=dest)
    except (MigrationError, ConfigError) as err:
        typer.echo(f"{control_file} cannot be translated:\n{err}", err=True)
        raise typer.Exit(1) from None
    for warning in result.warnings:
        typer.echo(f"WARNING {warning}", err=True)
    text = result.dump()
    if output is None:
        typer.echo(text, nl=False)
    else:
        output.write_text(text)
        typer.echo(f"wrote {output}", err=True)


@app.command()
def version():
    """Print the version of ClimateGraph, as recorded in the package metadata."""
    print(f"ClimateGraph version {_package_version('ClimateGraph')}")


if __name__ == "__main__":
    app()
