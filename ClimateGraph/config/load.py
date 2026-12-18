"""Reading a v2 control file: ``extends``, paths, ``plots.defaults``, validation."""

import copy
import json
import os
from pathlib import Path

import yaml
from pydantic import ValidationError

from .model import ConfigFile
from .plots import STYLE_KEYS, plot_field_names

READERS = {".json": json.load, ".yaml": yaml.safe_load, ".yml": yaml.safe_load}

# v1 keys a v2 file may still carry, and what replaced each.
RENAMED = {
    "analysis": "environment",
    "data": "compare, or source in a map",
    "domains": "where",
    "time": "when",
    "dim_reduce": "reduce",
    "dataset": "source",
    "subplots": "layers",
    "base": "sources: [grid, stations]",
    "superposed": "sources: [grid, stations]",
    "topology": "nothing: the reader implies it",
    "metadata": "sites: {table: ...}",
    "station_key": "sites: {key: ...}",
    "station_name": "sites: {id: ...}",
    "output_path": "output",
}


class ConfigError(ValueError):
    """A control file that cannot be used, with every problem it has."""


def is_v2(raw: dict) -> bool:
    """Whether a parsed control file is v2 (it has ``environment:``)."""
    return isinstance(raw, dict) and "environment" in raw


def read_file(path: Path) -> dict:
    """Parse one YAML or JSON file into a dict.

    Raises
    ------
    ConfigError
        If the suffix is unknown or the top level is not a mapping.
    """
    reader = READERS.get(path.suffix.lower())
    if reader is None:
        raise ConfigError(f"{path}: expected one of {sorted(READERS)}.")
    with open(path) as handle:
        try:
            data = reader(handle)
        except (yaml.YAMLError, json.JSONDecodeError) as err:
            raise ConfigError(
                f"{path}: not valid {path.suffix.lstrip('.')} ({err})"
            ) from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the top level must be a mapping.")
    return data


def deep_merge(base: dict, override: dict) -> dict:
    """``override`` on top of ``base``: mappings merge, everything else replaces."""
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _resolve(base: Path, value):
    """A path written in a file, made absolute against that file's folder."""
    if not isinstance(value, str):
        return value
    expanded = os.path.expanduser(value)
    return os.path.normpath(expanded if os.path.isabs(expanded) else base / expanded)


def _resolve_paths(data: dict, base: Path) -> None:
    """Make every path field of one file absolute, in place."""
    env = data.get("environment")
    if isinstance(env, dict):
        for key in ("output", "cache"):
            if key in env:
                env[key] = _resolve(base, env[key])
    for source in (data.get("sources") or {}).values():
        if not isinstance(source, dict):
            continue
        path = source.get("path")
        if isinstance(path, list):
            source["path"] = [_resolve(base, p) for p in path]
        elif path is not None:
            source["path"] = _resolve(base, path)
        sites = source.get("sites")
        if isinstance(sites, dict) and "table" in sites:
            sites["table"] = _resolve(base, sites["table"])
        points = source.get("points")
        if isinstance(points, str):
            source["points"] = _resolve(base, points)
        elif isinstance(points, dict) and "table" in points:
            points["table"] = _resolve(base, points["table"])
        read = source.get("read")
        if isinstance(read, dict) and "save_to" in read:
            read["save_to"] = _resolve(base, read["save_to"])
    for entry in (data.get("where") or {}).values():
        shapefile = entry.get("shapefile") if isinstance(entry, dict) else None
        if isinstance(shapefile, dict) and "path" in shapefile:
            shapefile["path"] = _resolve(base, shapefile["path"])


def load_raw(path: Path, _chain: tuple[Path, ...] = ()) -> dict:
    """Read a file and everything it ``extends``, merged, with absolute paths.

    Raises
    ------
    ConfigError
        On an ``extends`` cycle or an unreadable file.
    """
    path = Path(path).resolve()
    if path in _chain:
        cycle = " -> ".join(str(p) for p in (*_chain, path))
        raise ConfigError(f"extends cycle: {cycle}")
    data = read_file(path)
    _resolve_paths(data, path.parent)
    parent = data.pop("extends", None)
    if parent is not None:
        data = deep_merge(
            load_raw(Path(_resolve(path.parent, parent)), (*_chain, path)), data
        )
    # Top-level keys starting with "." only hold YAML anchors.
    return {k: v for k, v in data.items() if not str(k).startswith(".")}


def apply_plot_defaults(data: dict) -> dict:
    """Merge ``plots.defaults`` under every plot and drop it.

    Raises
    ------
    ConfigError
        If ``defaults`` sets a key no plot type has.
    """
    plots = data.get("plots")
    if not isinstance(plots, dict) or "defaults" not in plots:
        return data
    plots = dict(plots)
    defaults = plots.pop("defaults") or {}
    if not isinstance(defaults, dict):
        raise ConfigError("plots.defaults must be a mapping.")
    known = plot_field_names() | {"type"}
    problems = []
    for key in defaults:
        if key in known:
            continue
        if key in STYLE_KEYS:
            problems.append(
                f"plots.defaults.{key}: goes to matplotlib, so it belongs under style:."
            )
        else:
            problems.append(
                f"plots.defaults.{key}: no plot type has this key.{_renamed_hint(key)}"
            )
    if problems:
        raise ConfigError("\n".join(problems))
    data = dict(data)
    data["plots"] = {
        name: deep_merge(defaults, plot) if isinstance(plot, dict) else plot
        for name, plot in plots.items()
    }
    return data


# The same v1 key, written at the top of the file.
RENAMED_AT_TOP = {"data": "sources"}


def _renamed_hint(key, top: bool = False) -> str:
    hint = RENAMED_AT_TOP.get(key) if top else None
    hint = hint or RENAMED.get(key)
    return f" (in v2: {hint})" if hint else ""


def _location(loc: tuple, data) -> str:
    """A pydantic error location as a path through the file.

    Drops the parts pydantic adds for union members: a plot's or layer's
    ``type`` tag, and type descriptions.
    """
    parts = []
    node = data
    for part in loc:
        if isinstance(part, str) and (
            "[" in part or "(" in part or part.startswith("function-")
        ):
            continue
        if isinstance(node, dict) and part not in node:
            if (
                part == node.get("type")
                or not str(part).isidentifier()
                or part[:1].isupper()
            ):
                continue
        elif isinstance(part, str) and not isinstance(node, (dict, list)):
            # A union member's name, reached while the value is a scalar.
            continue
        parts.append(str(part))
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and isinstance(part, int) and part < len(node):
            node = node[part]
        else:
            node = None
    return ".".join(parts)


# Errors a union reports for the members a value did not try to be.
_BRANCH_MISMATCH = {
    "model_type",
    "dict_type",
    "none_required",
    "model_attributes_type",
    "list_type",
    "string_type",
}


def format_errors(err: ValidationError, data: dict) -> str:
    """One line per problem: where it is and what is wrong."""
    found = []
    for item in err.errors():
        where = _location(item["loc"], data)
        message = item["msg"].removeprefix("Value error, ")
        if item["type"] == "extra_forbidden" and item["loc"]:
            message += _renamed_hint(item["loc"][-1], top=len(item["loc"]) == 1)
        found.append((where, item["type"], message))
    # Where one member of a union explains the problem, at that place or
    # inside it, the other members' complaints are noise.
    explaining = [w for w, kind, _ in found if kind not in _BRANCH_MISMATCH]

    def explained(where: str) -> bool:
        return any(w == where or w.startswith(where + ".") for w in explaining)

    lines = [
        f"{w}: {m}" if w else m
        for w, kind, m in found
        if not (kind in _BRANCH_MISMATCH and explained(w))
    ]
    return "\n".join(dict.fromkeys(lines))


def validate(data: dict) -> ConfigFile:
    """Validate a merged v2 dict.

    Raises
    ------
    ConfigError
        Listing every problem, each with its location.
    """
    data = apply_plot_defaults(data)
    try:
        return ConfigFile.model_validate(data)
    except ValidationError as err:
        raise ConfigError(format_errors(err, data)) from None


def load_config(path: Path | str) -> ConfigFile:
    """Read and validate a v2 control file. Reads no data.

    Raises
    ------
    ConfigError
        If the file, or anything it extends, is not a valid v2 control file.
    """
    data = load_raw(Path(path))
    if not is_v2(data):
        raise ConfigError(
            f"{path}: not a v2 control file (no environment:). "
            "A v1 file can be translated with `ClimateGraph migrate`."
        )
    return validate(data)
