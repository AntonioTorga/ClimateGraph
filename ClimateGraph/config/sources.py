"""``sources:`` — what data exists and how to read it."""

import re
from pathlib import Path
from string import Formatter
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field, ValidationError, model_validator

from ClimateGraph.reader import Reader
from ClimateGraph.utils.dataset_utils import operation_names

from ._common import STRICT, ReduceSpec, Unit, check_reduce

# Placeholders a path may hold, expanded from what the plots request.
PATH_FIELDS = ("year", "month", "site")

# `nativa [unidad]` or `= expr [unidad]`, the unit optional.
_SHORT_VAR = re.compile(r"^(?P<body>.*?)\s*(?:\[(?P<unit>[^\[\]]*)\])?\s*$")


class VarSpec(BaseModel):
    """One variable of a source, in the long form."""

    model_config = STRICT

    name: str | None = None
    unit: Unit | None = None
    operation: str | None = None
    reduce: ReduceSpec | None = None

    @model_validator(mode="after")
    def _check(self) -> "VarSpec":
        """Require a name or an operation, and check the operation and reduce."""
        if self.name is None and self.operation is None:
            raise ValueError(
                "a variable needs a 'name' (read from the file) and/or an "
                "'operation' (composed from others)."
            )
        if self.operation is not None:
            operation_names(self.operation)
        check_reduce(self.reduce, allow_rest=False)
        return self


def parse_var(entry: "str | VarSpec") -> VarSpec:
    """Read a variable entry, short or long, into its long form.

    Parameters
    ----------
    entry : str | VarSpec
        ``"T2 [K]"``, ``"T2"``, ``"= (U10**2 + V10**2)**0.5 [m/s]"`` or a
        ``VarSpec``.

    Returns
    -------
    VarSpec
        The same variable, long form.

    Raises
    ------
    ValueError
        If the short form is empty or its unit or operation is invalid.
    """
    if isinstance(entry, VarSpec):
        return entry
    match = _SHORT_VAR.match(entry)
    body = match.group("body").strip()
    unit = match.group("unit")
    unit = unit.strip() if unit is not None else None
    if not body:
        raise ValueError(
            f"variable {entry!r} names neither a file variable nor an operation."
        )
    try:
        if body.startswith("="):
            return VarSpec(operation=body[1:].strip(), unit=unit or None)
        return VarSpec(name=body, unit=unit or None)
    except ValidationError as err:
        reason = err.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValueError(f"variable {entry!r}: {reason}") from err


def _check_short_var(entry: "str | VarSpec") -> "str | VarSpec":
    parse_var(entry)
    return entry


VarEntry = Annotated[str | VarSpec, AfterValidator(_check_short_var)]


class SitesConfig(BaseModel):
    """The station table of a source."""

    model_config = STRICT

    table: Path
    key: str | None = None
    """Column matching the data's station ids; None is the reader's default."""
    id: str | None = None
    """Column naming each station in titles and filenames; None is ``key``."""


class PointItem(BaseModel):
    """One named point, written inline."""

    model_config = STRICT

    name: str
    lat: float
    lon: float


class PointsTable(BaseModel):
    """A table of named points and the columns holding them."""

    model_config = STRICT

    table: Path
    name: str = "name"
    lat: str = "latitude"
    lon: str = "longitude"


def path_fields(path: str) -> set[str]:
    """The placeholder names a path holds.

    Raises
    ------
    ValueError
        If the braces are malformed.
    """
    return {name for _, name, _, _ in Formatter().parse(path) if name is not None}


class SourceConfig(BaseModel):
    """A source: files read by a reader, or a set of points with no values."""

    model_config = STRICT

    reader: str | None = None
    path: str | list[str] | None = None
    vars: dict[str, VarEntry] | list[str] | None = None
    reduce: ReduceSpec | None = None
    sites: SitesConfig | None = None
    points: Path | PointsTable | list[PointItem] | None = None
    read: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> "SourceConfig":
        """Check the source is one of the two shapes and consistent with its reader."""
        if self.points is not None:
            extra = [
                key
                for key in ("reader", "path", "vars", "reduce", "sites")
                if getattr(self, key) is not None
            ] + (["read"] if self.read else [])
            if extra:
                raise ValueError(
                    f"a points source is only its points; it cannot also set {extra}."
                )
            return self

        if self.reader is None or self.path is None:
            raise ValueError("a source needs 'reader' and 'path', or 'points'.")

        reader_cls = Reader.lookup(self.reader)
        try:
            reader_cls.Options.model_validate(self.read)
        except ValidationError as err:
            problems = "; ".join(
                f"read.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
                for e in err.errors()
            )
            raise ValueError(f"reader {self.reader!r}: {problems}") from err

        if reader_cls.sites_table and self.sites is None:
            raise ValueError(
                f"reader {self.reader!r} reads stations from a table: set "
                "sites: {table, key, id}."
            )
        if not reader_cls.sites_table and self.sites is not None:
            raise ValueError(f"reader {self.reader!r} does not take a station table.")

        for path in [self.path] if isinstance(self.path, str) else self.path:
            unknown = path_fields(path) - set(PATH_FIELDS)
            if unknown:
                raise ValueError(
                    f"path {path!r} uses {sorted(unknown)}; a path may hold "
                    f"{['{' + f + '}' for f in PATH_FIELDS]}."
                )
            if "site" in path_fields(path) and self.sites is None:
                raise ValueError(
                    f"path {path!r} uses {{site}} but the source has no sites."
                )

        check_reduce(self.reduce, allow_rest=False)
        self._check_operations()
        return self

    def _check_operations(self) -> None:
        """An operation may name ``x``, itself and the source's file variables."""
        if not isinstance(self.vars, dict):
            return
        specs = {name: parse_var(entry) for name, entry in self.vars.items()}
        base = {name for name, spec in specs.items() if spec.operation is None}
        for name, spec in specs.items():
            if spec.operation is None:
                continue
            allowed = base | ({"x", name} if spec.name is not None else set())
            unknown = operation_names(spec.operation) - allowed
            if unknown:
                raise ValueError(
                    f"variable {name!r}: operation references {sorted(unknown)}; "
                    f"it may use {sorted(allowed)}."
                )

    @property
    def form(self) -> str:
        """``grid``, ``points`` or ``obs``: the shape this source reads into."""
        if self.points is not None:
            return "points"
        from ClimateGraph.data.forms import form_kind

        return form_kind(Reader.lookup(self.reader).topology)

    def native_unit(self, var: str) -> str | None:
        """The unit a variable is declared in here; None when undeclared."""
        if not isinstance(self.vars, dict) or var not in self.vars:
            return None
        return parse_var(self.vars[var]).unit

    @property
    def has_periods(self) -> bool:
        """Whether each row of this source says the period it covers."""
        return bool(self.read.get("start_col") and self.read.get("end_col"))

    def var_names(self) -> set[str] | None:
        """Canonical names this source declares; None when it keeps every variable."""
        if self.points is not None:
            return set()
        if self.vars is None:
            return None
        return set(self.vars)
