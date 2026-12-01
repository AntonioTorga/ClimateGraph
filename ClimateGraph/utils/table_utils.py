"""Reading the small tables that describe a dataset rather than hold it.

Station metadata, point lists, display names. These are sidecars: a few
hundred rows read once at parse or read time, as opposed to the data itself.
Kept apart from the readers because the parser needs them too, before any
reader has run.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd

EXCEL_SUFFIXES = (".xlsx", ".xls")

# Tolerated header spellings for each column of a table of named points.
POINT_COLUMN_ALIASES = {
    "name": ("name", "site", "station", "id"),
    "lat": ("latitude", "lat", "latitud"),
    "lon": ("longitude", "lon", "longitud"),
}


def read_table(path: Path) -> pd.DataFrame:
    """Read a sidecar table — Excel by suffix, else CSV.

    Parameters
    ----------
    path : Path
        The table to read.

    Returns
    -------
    pd.DataFrame
        The table, with its headers as written.
    """
    if Path(path).suffix.lower() in EXCEL_SUFFIXES:
        return pd.read_excel(path, engine="openpyxl")
    return pd.read_csv(path)


def norm_key(value) -> str:
    """Canonicalise a station id so the two sides of a join can meet.

    Numeric ids (whether stored as ``int``, ``float`` like ``109.0``, or the
    string ``"104"``) collapse to their integer string form, so a filename
    stem matches an ``int`` id in a metadata column. Everything else is
    stringified and stripped.

    Parameters
    ----------
    value : Any
        An id from either side of the join.

    Returns
    -------
    str
        The canonical form.
    """
    try:
        f = float(value)
    except (ValueError, TypeError):
        return str(value).strip()
    return str(int(f)) if f == int(f) else str(f)


def strip_accents(text: str) -> str:
    """Drop diacritics, leaving the base letters.

    Parameters
    ----------
    text : str
        Any text.

    Returns
    -------
    str
        The text with combining marks removed, e.g. ``"Guamaní"`` ->
        ``"Guamani"``.
    """
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def resolve_column(columns, logical: str, configured: str | None, aliases) -> str:
    """Find the column holding a logical field, by configured name or alias.

    The configured name is tried first so a control file always wins over the
    guesses, and the match is case-insensitive because header capitalisation
    varies between sources.

    Parameters
    ----------
    columns : Iterable[str]
        The table's headers.
    logical : str
        What is being looked for, used in the error message.
    configured : str | None
        The name the control file gave, if any.
    aliases : Iterable[str]
        Spellings to fall back on.

    Returns
    -------
    str
        The matching header, as spelled in the table.

    Raises
    ------
    ValueError
        If no candidate matches, naming what was looked for and what is there.
    """
    lower = {str(c).lower(): c for c in columns}
    candidates = [c for c in (configured, *aliases) if c is not None]
    for candidate in candidates:
        if str(candidate).lower() in lower:
            return lower[str(candidate).lower()]
    raise ValueError(
        f"Table is missing a {logical!r} column "
        f"(looked for {candidates}); has {list(columns)}."
    )
