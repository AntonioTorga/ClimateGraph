"""The planner: what every figure needs, as a graph of steps run once.

``build`` reads the control file into a graph and the figures it feeds,
``execute`` runs the graph, and ``assemble`` turns the results into each
figure's layers ready to draw.
"""

from .build import FigureRecipe, Plan, build
from .describe import describe
from .needs import LayerNeed, needs_of
from .runner import FigureData, LayerData, assemble, execute, run

__all__ = [
    "FigureData",
    "FigureRecipe",
    "LayerData",
    "LayerNeed",
    "Plan",
    "assemble",
    "build",
    "describe",
    "execute",
    "needs_of",
    "run",
]
