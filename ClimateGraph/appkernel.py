"""Running a control file: logging, the dask cluster, then plan, compute and draw.

The main loop lives in :meth:`AppKernel.run`.
"""

import logging
import sys
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

log = logging.getLogger(__name__)

# ``module`` is the calling file's bare name, so the origin shows without the
# dotted path. The severity is already implied by which stream a record is on.
_PLAIN_FORMAT = "%(module)-14s %(message)s"
# Debug puts every record on one stream, so each needs its full origin.
_DEBUG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"

_SGR = {logging.WARNING: "33", logging.ERROR: "31", logging.CRITICAL: "1;31"}
_BOLD, _RESET = "\033[1m", "\033[0m"


def _tty() -> bool:
    """Whether stdout is a terminal rather than a file or a pipe."""
    return sys.stdout.isatty()


def _bold(text: str) -> str:
    """Embolden for a terminal, leave untouched for a redirected log."""
    return f"{_BOLD}{text}{_RESET}" if _tty() else text


def _elapsed(seconds: float) -> str:
    """Render a duration the way a person reads one."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    return f"{int(seconds // 60)}m{int(seconds % 60):02d}s"


class _SeverityColour(logging.Formatter):
    """Tint a record by severity.

    Installed only on a TTY, so a redirected log never receives escape codes.
    """

    def format(self, record):
        text = super().format(record)
        sgr = _SGR.get(record.levelno)
        return f"\033[{sgr}m{text}{_RESET}" if sgr else text


class AppKernel:
    """Runs a control file: sets up logging and the cluster, then plans, computes and draws."""

    def __init__(self):
        """Create a kernel. Settings are filled by :meth:`run`."""
        self.debug = None
        self.verbose = None
        self.output_path = None
        self.workers = None

    def _configure_logging(self):
        """Route records to stdout or stderr by severity, and set verbosity.

        Three levels. ``normal`` reports what is being rendered; ``verbose``
        adds per-stage detail; ``debug`` additionally puts everything on one
        stream so a trace reads in order.

        Routine output goes to **stdout**. A scheduler that splits the streams
        (``#SBATCH -o out.log -e err.log``) then leaves the error file empty on
        a clean run, instead of filling it with INFO and reading as a failure.

        The only place in the codebase that calls ``logging.basicConfig``.
        ``force=True`` so this always wins regardless of import order, and so
        it can be called twice — once on the CLI flags before the control file
        is read, once more with the file's own settings.

        The root logger stays at INFO so third-party libraries (matplotlib,
        PIL, …) never spray DEBUG. Only the ``ClimateGraph`` package logger is
        raised; its records still reach the root handler, so our own trace
        shows while the noisy libraries stay quiet.

        ``distributed`` is the exception that needs lowering rather than
        raising: it logs every nanny and scheduler transition at INFO, which was
        209 of the 249 lines of a decade-scale run against 12 of our own.
        WARNING keeps the one thing worth seeing — ``distributed.worker``
        reporting a task that failed — and drops the rest.
        """
        formatter = _SeverityColour if _tty() else logging.Formatter
        out = logging.StreamHandler(sys.stdout)
        handlers = [out]

        if self.debug:
            out.setLevel(logging.DEBUG)
            out.setFormatter(formatter(_DEBUG_FORMAT))
        else:
            # The split already says what a record is, so routine output needs
            # no prefix and only the stderr side is tagged.
            out.addFilter(lambda record: record.levelno < logging.WARNING)
            out.setFormatter(formatter(_PLAIN_FORMAT))
            err = logging.StreamHandler(sys.stderr)
            err.setLevel(logging.WARNING)
            err.setFormatter(formatter(f"%(levelname)s {_PLAIN_FORMAT}"))
            handlers.append(err)

        logging.basicConfig(level=logging.INFO, handlers=handlers, force=True)
        logging.getLogger("ClimateGraph").setLevel(
            logging.DEBUG if (self.debug or self.verbose) else logging.INFO
        )
        logging.getLogger("distributed").setLevel(
            logging.DEBUG if self.debug else logging.WARNING
        )

    def run(
        self,
        control_path: Path,
        debug_override: bool = False,
        verbose_override: bool = False,
        mode: str = "run",
        force: bool = False,
    ):
        """Run a control file: plan, execute once, draw every figure.

        Reports the plan before reading, then per plot the figures written
        and how long they took. Every step runs before the first plot draws.

        Parameters
        ----------
        control_path : Path
            The control file.
        debug_override, verbose_override : bool, optional
            CLI flags, ORed with ``environment.log``.
        mode : str, optional
            ``run`` computes what the cache lacks and draws; ``process`` only
            computes and saves; ``graph`` draws from the cache alone and never
            reads a source.
        force : bool, optional
            Compute every step again, ignoring and rewriting the cache.

        Raises
        ------
        CacheMiss
            In ``graph`` mode, when a step the figures need is not saved.
        """
        from ClimateGraph.config import load_config
        from ClimateGraph.plot.render import render
        from ClimateGraph.products import assemble, build, describe, execute
        from ClimateGraph.products.cache import Cache, CacheMiss

        self.debug, self.verbose = debug_override, verbose_override
        self._configure_logging()

        cfg = load_config(control_path)
        environment = cfg.environment
        self.workers = environment.workers
        self.output_path = environment.output
        self.debug = debug_override or environment.log == "debug"
        self.verbose = verbose_override or environment.log == "verbose"
        self._configure_logging()
        if environment.log == "quiet" and not (self.debug or self.verbose):
            logging.getLogger("ClimateGraph").setLevel(logging.WARNING)

        plan = build(cfg)
        cache = Cache.of(plan)
        if cache is None and mode == "graph":
            raise CacheMiss([], None)
        if cache is None and mode == "process":
            log.warning(
                "environment.cache is false: process computes and saves nothing."
            )
        log.info("Run summary")
        for line in describe(plan):
            log.info("  %s", line.strip())

        started = time.perf_counter()
        # graph mode reads no source and starts no cluster.
        cluster = nullcontext() if mode == "graph" else self._dask_client()
        with cluster:
            results = execute(plan, cache, force=force, only_cache=mode == "graph")
            log.info("Data ready in %s", _elapsed(time.perf_counter() - started))
            if mode == "process":
                log.info(
                    _bold("Done: %d step(s) ready in %s -> %s"),
                    len(results),
                    _elapsed(time.perf_counter() - started),
                    cache.root if cache is not None else "nowhere",
                )
                return
            figures = assemble(plan, results)
            by_plot = {
                name: [f for f in figures if f.plot == name] for name in cfg.plots
            }
            for index, (name, own) in enumerate(by_plot.items(), start=1):
                log.info(_bold("[%d/%d] %s"), index, len(by_plot), name)
                drawn = time.perf_counter()
                for figure in own:
                    render(figure, cfg)
                log.info(
                    "      %d figures in %s",
                    len(own),
                    _elapsed(time.perf_counter() - drawn),
                )
        log.info(
            _bold("Done: %d figures in %s -> %s"),
            len(figures),
            _elapsed(time.perf_counter() - started),
            environment.output,
        )

    @contextmanager
    def _dask_client(self):
        """Yield a dask client, or ``None`` when no cluster was requested.

        One thread per worker: libnetcdf is not thread-safe, so reads serialise
        behind a global lock that is held per process. Threads therefore queue
        on it while processes read in parallel.

        Yields
        ------
        dask.distributed.Client or None
        """
        if not self.workers:
            yield None
            return
        from dask.distributed import Client, LocalCluster

        # Importing distributed runs `initialize_logging`, which sets its own
        # logger to INFO and undoes `_configure_logging`. Hence here, after the
        # import, rather than there. `dask.config` is no use: that runs at
        # import too, so setting it afterwards changes nothing.
        logging.getLogger("distributed").setLevel(
            logging.DEBUG if self.debug else logging.WARNING
        )
        cluster = LocalCluster(n_workers=self.workers, threads_per_worker=1)
        client = Client(cluster)
        log.info("Cluster: %d workers x 1 thread.", self.workers)
        try:
            yield client
        finally:
            # Tearing the cluster down raises CommClosedError out of several
            # loggers at once; the work is already finished, so it is noise.
            dask_log = logging.getLogger("distributed")
            level = dask_log.level
            dask_log.setLevel(logging.CRITICAL)
            try:
                client.close()
                cluster.close()
            finally:
                dask_log.setLevel(level)
