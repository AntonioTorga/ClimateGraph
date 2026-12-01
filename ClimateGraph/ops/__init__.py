"""Operators: pure functions from forms to forms.

Each takes ``Grid``, ``Points``, ``Obs`` or ``Reduced`` and returns one, and
records itself in the data's history. Plots do not call them in a fixed order;
the planner does (Etapa 5), from what the control file asks.
"""

from .aggregate import aggregate_time
from .bin import bin_rows
from .compare import Comparison
from .mask import mask_like
from .reduce import reduce
from .regrid import regrid
from .sample import sample_at
from .select import select

__all__ = [
    "Comparison",
    "aggregate_time",
    "bin_rows",
    "mask_like",
    "reduce",
    "regrid",
    "sample_at",
    "select",
]
