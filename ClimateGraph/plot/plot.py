"""Figure generation.

The abstract base for every plot type: resolves the domains a figure runs
under, iterates the time, domain and variable product, and handles axis
decoration and saving so the concrete types only draw.
"""

import logging
from abc import ABC, abstractmethod
from pathlib import Path

import matplotlib as mpl
from pydantic import BaseModel

mpl.use("Agg")
import matplotlib.pyplot as plt

from ClimateGraph.data import Data
from ClimateGraph.domain import Domain
from ClimateGraph.utils.general_utils import interval_stamp, normalize_time
from ClimateGraph.utils.plot_utils import slugify
from ClimateGraph.utils.registry import RegistryMixin

from .axes import FIGURE_KWARGS, SAVEFIG_KWARGS, apply_grid, decorate_axes
from .axes import grid_positions as _grid_positions  # noqa: F401
from .axes import grid_style as _grid_style  # noqa: F401

log = logging.getLogger(__name__)


class Plot(RegistryMixin, ABC):
    """The Plot abstract class.

    A class that abstracts the plot definition and interface.
    This class contains and implements attributes and methods common to all the plot subclasses.
    """

    registry: dict[str, type["Plot"]] = dict()
    aliases: list[str] = list()
    config: type["BaseModel"] | None = None

    @classmethod
    def create(
        cls,
        name: str,
        type: str,
        plot_config: BaseModel,
        data_registry: dict[str, Data],
        domain_registry: dict[str, Domain],
        output_path: Path,
    ) -> "Plot":
        """Creation of a Plot object with the adequate Plot subclass. Meant to be set and lazily ran.

        Parameters
        ----------
        name : str
            Name of the object, used for reference inside ClimateGraph execution.
        type : str
            Type of Plot, used for lookup in the Plot registry.
        plot_config : BaseModel
            BaseModel object of the corresponding config as a Pydantic model. Used as arguments for the actual plotting.
        data_registry : dict[str, Data]
            Dictionary with all the Data references so Plot's can use them for plotting.
        domain_registry : dict[str, Domain]
            Dictionary with all the Domain references so Plot's can use them for plotting.
        output_path : Path
            Path in which to leave the plot results.

        Returns
        -------
        Plot
            _description_
        """
        plot_class = cls.get_plot_class(type)
        return plot_class(
            name,
            plot_config=plot_config,
            data_registry=data_registry,
            domain_registry=domain_registry,
            output_path=output_path,
        )

    def __init__(
        self, name, plot_config, data_registry, domain_registry, output_path, **kwargs
    ):
        """Plot initialization dunder method.

        Parameters
        ----------
        name : str
            Name of the object, used for reference inside ClimateGraph execution.
        plot_config : BaseModel
            BaseModel object of the corresponding config as a Pydantic model. Used as arguments for the actual domain handling.
        data_registry : dict[str, Data]
            Dictionary with all the Data references so Plot's can use them for plotting.
        domain_registry : dict[str, Domain]
            Dictionary with all the Domain references so Plot's can use them for plotting.
        output_path : Path
            Path in which to leave the plot results.
        """
        self.plot_config = plot_config

        self.name = name
        self.data = data_registry
        self.domains = domain_registry
        # The one place the plot config's extras are read; everything
        # downstream goes through plot_kwargs. Explicit kwargs win, so a
        # caller can override what the control file declared.
        self.plot_kwargs = {**(plot_config.model_extra or {}), **kwargs}

        # Not created here: `savefig` makes the whole parent chain when it
        # actually writes, so building a plot has no effect on disk.
        self.output_path = Path(output_path / name)

        self._done = False
        # Counted here rather than inferred from `expected_figures`, which is a
        # pre-run estimate: the two differing is itself worth seeing.
        self.figures_written = 0

    @classmethod
    def check_plot_class(cls, type: str) -> bool:
        """Return True if ``type`` names a registered plot."""
        return cls.check_class(type)

    @classmethod
    def get_plot_class(cls, name: str):
        """Look up a registered plot subclass by name."""
        return cls.get_class(name)

    @abstractmethod
    def plot(self):
        """Abstract method. Run the plot operation with the instance attributes and plot configuration."""
        pass

    def resolve_domains(self) -> dict[str, Domain | None]:
        """Select the domains this plot references from the registry.

        Falls back to a single unnamed no-op slot (``{"": None}``) when the plot
        declares no domains, so callers can iterate uniformly.

        Returns
        -------
        dict[str, Domain | None]
            Mapping of domain name to Domain (or ``None`` for the no-op slot).
        """
        domains = {
            name: dom
            for name, dom in self.domains.items()
            if name in self.plot_config.domains
        }
        return domains or {"": None}

    def expected_figures(self) -> int:
        """How many figures this plot will write, read off the config alone.

        Every plot type nests time x domains x vars, so the product is exact.
        It opens no file, which is what lets a run report its size up front.

        Returns
        -------
        int
            Number of figures, at least one.
        """
        plot_vars = self.plot_config.vars
        return (
            len(normalize_time(getattr(self.plot_config, "time", None)))
            * len(self.resolve_domains())
            * (len(plot_vars) if plot_vars else 1)
        )

    def active_axes(self) -> list[str]:
        """Token names of the axes that fan this plot out.

        An axis contributing one value distinguishes nothing, so a plot that
        renders once is named exactly as it was written.

        Returns
        -------
        list[str]
            The token names, in the order the vocabulary declares them.
        """
        plot_vars = self.plot_config.vars
        counts = {
            "time": len(normalize_time(getattr(self.plot_config, "time", None))),
            "domain": len(self.resolve_domains()),
            "var": len(plot_vars) if plot_vars else 1,
        }
        return [token for token, count in counts.items() if count > 1]

    def figure_tokens(
        self, dom: Domain | None, var_token: str, time_interval: str | None
    ) -> tuple[dict, dict]:
        """The template vocabulary for one figure, to read and to save under.

        Two dicts rather than one because a title and a path want different
        things from the same name: "Quinta Normal" belongs in a title and
        ``quinta-normal`` in a filename. Only the values differ — the keys are
        the same vocabulary, so one template works in both places.

        Parameters
        ----------
        dom : Domain | None
            The domain this figure runs under, or None for the no-op slot.
        var_token : str
            How the variable (or variables) read on this figure.
        time_interval : str | None
            The interval being rendered, or None for the whole record.

        Returns
        -------
        tuple[dict, dict]
            Tokens for a title, then the same tokens made safe for a path.
        """
        label = dom.label if dom is not None else ""
        key = dom.name if dom is not None else ""
        display = {
            "time": interval_stamp(time_interval),
            "domain": label,
            "domain_key": key,
            "var": var_token,
        }
        # Only the names a user may have written land in a path; the stamp and
        # the variable are filename-safe as they are built.
        safe = {**display, "domain": slugify(label), "domain_key": slugify(key)}
        return display, safe

    def compose_title(self, default: str, tokens: dict) -> str:
        """The figure's title, formatted from its tokens.

        Parameters
        ----------
        default : str
            The title to use when the config declares none.
        tokens : dict
            The display vocabulary from ``figure_tokens``.

        Returns
        -------
        str
            The title. A config template with no fields comes back unchanged.
        """
        return self.plot_kwargs.get("title", default).format(**tokens)

    def figure_kwargs(self, **defaults) -> dict:
        """Build the kwargs for ``plt.figure`` from ``plot_kwargs``.

        Picks the figure-relevant keys (see ``FIGURE_KWARGS``) out of the
        user-supplied ``plot_kwargs`` and layers them on top of any ``defaults``
        the caller passes, so a plot method only has to write
        ``plt.figure(**self.figure_kwargs(figsize=(8, 5)))`` instead of a
        per-key ``.get`` for each matplotlib knob.

        Parameters
        ----------
        **defaults
            Per-plot fallbacks (e.g. ``figsize``) used when the user didn't
            supply that key in the YAML.

        Returns
        -------
        dict
            Kwargs ready to splat into ``plt.figure``.
        """
        merged = {"figsize": (6, 6), "layout": "constrained", **defaults}
        merged.update({k: v for k, v in self.plot_kwargs.items() if k in FIGURE_KWARGS})
        return merged

    def savefig_kwargs(self, **defaults) -> dict:
        """Build the kwargs for ``figure.savefig`` from ``plot_kwargs``.

        Same idea as ``figure_kwargs`` but for the save-relevant keys (see
        ``SAVEFIG_KWARGS``).

        Returns
        -------
        dict
            Kwargs ready to splat into ``figure.savefig``.
        """
        merged = {"dpi": 400, "format": "jpg", "transparent": False, **defaults}
        merged.update(
            {k: v for k, v in self.plot_kwargs.items() if k in SAVEFIG_KWARGS}
        )
        return merged

    def _decorate_axes(self, figure: mpl.figure.Figure):
        """Apply the config's axis decoration to every data axes."""
        decorate_axes(
            figure,
            getattr(self.plot_config, "grid", None),
            getattr(self.plot_config, "xticks", None),
            getattr(self.plot_config, "yticks", None),
            self.name,
        )

    def _apply_grid(self, ax, grid, is_geo: bool):
        """Draw the dashed reference lines on one axes."""
        apply_grid(ax, grid, is_geo)

    def _finalize(self, figure: mpl.figure.Figure, filename: str):
        """Post-render pipeline: decorate the axes, then write the figure.

        The single place every plot class funnels through once its data is drawn
        (mirrors ``Reader.read -> _postprocess -> _finalize``). Additional
        figure-level decorators hook in here rather than inside ``savefig``,
        which stays a pure writer.

        Parameters
        ----------
        figure : mpl.figure.Figure
            Matplotlib figure to decorate and save.
        filename : str
            Filename to be used. Doesn't have to include file format, just name.
        """
        self._decorate_axes(figure)
        self.savefig(figure, filename)

    def savefig(self, figure: mpl.figure.Figure, filename: str):
        """Matplotlib Figure saving. Used by plot function to save to system. Manages kwargs given through the plot configuration relevant to saving.

        Parameters
        ----------
        figure : mpl.figure.Figure
            Matplotlib figure to be saved.
        filename : str
            Filename to be used. Doesn't have to include file format, just name.
        """
        target = self.output_path / filename
        # A filename template may name subdirectories, e.g. "{var}/{domain}".
        target.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(target, **self.savefig_kwargs())
        self.figures_written += 1
        log.debug("wrote %s", target)

        plt.close(fig=figure)
