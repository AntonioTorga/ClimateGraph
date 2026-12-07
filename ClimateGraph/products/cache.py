"""The disk cache: each small step's result as a NetCDF file, with what made it.

A file is named after what it holds, compressed, and four characters of the
step's key: ``cmp_DMC+WRF_prueba_2015-2019_3f9a.nc``. Inside, its manifest
records the step's key, the steps before it and the files every source would
open, with their size and modification time. A saved result is valid while
its key and those files are unchanged, so checking it opens no data file.
"""

from __future__ import annotations

import json
import logging
import os
import re
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from ClimateGraph.data.forms import FORMS, Form
from ClimateGraph.utils.general_utils import manage_time_interval

from .build import Plan

log = logging.getLogger(__name__)

# Version of the file layout; files of another version are not read.
FORMAT = 1
MANIFEST = "climategraph_manifest"
CONTENT = "climategraph_content"
# Prefix of attributes stored as JSON: lists, dicts and booleans.
JSON_PREFIX = "climategraph_json_"
# Steps whose results are never written: reads and picks.
UNSAVED = frozenset({"ingest", "pick"})
SHORT_OPS = {
    "select": "sel",
    "units": "uni",
    "compare": "cmp",
    "aggregate": "agg",
    "reduce": "red",
}


class CacheMiss(RuntimeError):
    """A run that may not read sources needs steps the cache does not hold."""

    def __init__(self, missing: list[str], root: Path | None):
        self.missing = missing
        self.root = root
        where = f" in {root}" if root else ""
        shown = "\n".join(f"  {name}" for name in missing) or "  (no cache)"
        super().__init__(
            f"not in the cache{where}, or out of date; run `ClimateGraph process` first:\n{shown}"
        )


class Cache:
    """The saved results of one plan's steps, in one folder."""

    def __init__(self, root: Path, plan: Plan):
        self.root = Path(root)
        self.plan = plan
        self._files: dict[str, list] = {}
        self._valid: dict[str, bool] = {}
        self.changes: dict[str, list[str]] = {}
        """Why saved results no longer hold, each reason with the steps it affects."""

    @classmethod
    def of(cls, plan: Plan) -> Cache | None:
        """The cache ``environment.cache`` names, or None when it is turned off."""
        root = plan.cfg.environment.cache_dir()
        return None if root is None else cls(root, plan)

    # ---- names ---------------------------------------------------------------

    def cacheable(self, key: str) -> bool:
        """Whether a step's result is saved: everything small, never a grid with time."""
        node = self.plan.graph.nodes[key]
        return node.op not in UNSAVED and node.kind != "grid"

    def name(self, key: str) -> str:
        """The file name of a step's result."""
        return f"{self._stem(key)}_{key[:4]}.nc"

    def path(self, key: str) -> Path:
        return self.root / self.name(key)

    def _stem(self, key: str) -> str:
        node = self.plan.graph.nodes[key]
        context = self._context(key)
        op = SHORT_OPS.get(node.op, node.op)
        if node.op == "aggregate":
            op = f"{op}-{node.params.get('step', node.params['timestep'])}"
        parts = [op, "+".join(context["sources"])]
        if node.op == "reduce":
            parts.append(node.params["var"])
        if context["where"]:
            parts.append(context["where"])
        if context["when"]:
            parts.append(compact_when(context["when"]))
        return "_".join(_slug(p) for p in parts if p)

    def _context(self, key: str) -> dict:
        """The sources, place and period a step's result covers, from the steps before it."""
        graph = self.plan.graph
        node = graph.nodes[key]
        if node.op == "compare":
            sources = list(node.params["compare"])
        elif node.op == "pick" or node.op == "reduce":
            sources = [node.params["source"]]
        else:
            sources = []
        where = when = None
        for k in reversed(graph.upstream(key)):
            up = graph.nodes[k]
            if up.op == "pick" and not sources:
                sources = [up.params["source"]]
            if up.op == "select":
                if not sources:
                    sources = [up.params["source"]]
                where = where or up.params["where"]
                when = when or up.params["when"]
        return {"sources": sources, "where": where, "when": when}

    # ---- manifests -------------------------------------------------------------

    def manifest(self, key: str) -> dict:
        """What made a step's result: its key, the steps before it, the files behind it."""
        graph = self.plan.graph
        chain = graph.upstream(key)
        return {
            "format": FORMAT,
            "climategraph": _climategraph_version(),
            "key": key,
            "chain": [
                {"op": graph.nodes[k].op, "params": graph.nodes[k].params}
                for k in chain
            ],
            "files": {
                graph.nodes[k].params["source"]: self._source_files(k)
                for k in chain
                if graph.nodes[k].op == "ingest"
            },
        }

    def _source_files(self, ingest_key: str) -> list:
        """``[path, size, mtime]`` of every file a read could open, listed once per read."""
        if ingest_key not in self._files:
            params = self.plan.graph.nodes[ingest_key].params
            source = self.plan.sources[params["source"]]
            listed = []
            for path in source.candidates(params["when"], params["sites"]):
                try:
                    stat = os.stat(path)
                    listed.append([str(path), stat.st_size, stat.st_mtime_ns])
                except OSError:
                    listed.append([str(path), None, None])
            self._files[ingest_key] = listed
        return self._files[ingest_key]

    def valid(self, key: str) -> bool:
        """Whether the saved result of a step is there and still matches; says why not when it changed."""
        if key not in self._valid:
            self._valid[key] = self._check(key)
        return self._valid[key]

    def _check(self, key: str) -> bool:
        current = _jsonable(self.manifest(key))
        stored = read_manifest(self.path(key))
        reason = None
        if stored is None:
            older = self._sibling(key)
            if older is not None:
                reason = _what_changed(older, current)
        elif stored.get("format") != FORMAT:
            reason = "saved by another version of ClimateGraph"
        elif stored.get("key") != key:
            reason = _what_changed(stored, current)
        elif stored.get("files") != current["files"]:
            reason = _files_changed(stored["files"], current["files"])
        else:
            return True
        if reason:
            self.changes.setdefault(reason, []).append(self.name(key))
        return False

    def report(self) -> None:
        """Say once per reason why saved results are computed again."""
        for reason, names in self.changes.items():
            shown = ", ".join(names[:2]) + (
                f" and {len(names) - 2} more" if len(names) > 2 else ""
            )
            log.info("Cache: %s; computing again %s.", reason, shown)
        self.changes.clear()

    def _sibling(self, key: str) -> dict | None:
        """The manifest of the newest file for the same thing made with other parameters, if any."""
        paths = self.root.glob(f"{self._stem(key)}_????.nc")
        for path in sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True):
            stored = read_manifest(path)
            if stored is not None:
                return stored
        return None

    # ---- reading and writing ----------------------------------------------------

    def save(self, key: str, result) -> Path:
        """Write a step's result with its manifest; atomic, so a crash leaves no half file."""
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        manifest = json.dumps(_jsonable(self.manifest(key)))
        try:
            if isinstance(result, dict):
                root = xr.Dataset(
                    attrs={
                        MANIFEST: manifest,
                        CONTENT: json.dumps({"type": "forms", "names": list(result)}),
                    }
                )
                root.to_netcdf(temporary, mode="w")
                for name, form in result.items():
                    ds = _writable(form.ds, {"type": "form", "kind": form.kind})
                    ds.to_netcdf(
                        temporary, mode="a", group=name, encoding=_compressed(ds)
                    )
            elif isinstance(result, Form):
                content = {"type": "form", "kind": result.kind, "name": result.name}
                ds = _writable(result.ds, content)
                ds.attrs[MANIFEST] = manifest
                ds.to_netcdf(temporary, mode="w", encoding=_compressed(ds))
            else:
                content = {"type": "array", "name": result.name}
                ds = _writable(result.rename("value").to_dataset(), content)
                ds.attrs[MANIFEST] = manifest
                ds.to_netcdf(temporary, mode="w", encoding=_compressed(ds))
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        self._valid[key] = True
        log.debug("cache: wrote %s", target.name)
        return target

    def load(self, key: str):
        """A step's saved result, in memory."""
        path = self.path(key)
        with xr.open_dataset(path) as root:
            content = json.loads(root.attrs[CONTENT])
            if content["type"] == "forms":
                names = content["names"]
            else:
                ds = _restored(root.load())
        log.debug("cache: loaded %s", path.name)
        if content["type"] == "forms":
            out = {}
            for name in names:
                with xr.open_dataset(path, group=name) as group:
                    kind = json.loads(group.attrs[CONTENT])["kind"]
                    ds = _restored(group.load())
                out[name] = FORMS[kind](ds, name)
            return out
        if content["type"] == "form":
            return FORMS[content["kind"]](ds, content["name"])
        da = ds["value"]
        return da.rename(content["name"])


def read_manifest(path: Path) -> dict | None:
    """The manifest a cache file holds, or None when the file is missing or unreadable."""
    if not path.exists():
        return None
    try:
        with xr.open_dataset(path) as ds:
            return json.loads(ds.attrs[MANIFEST])
    except (OSError, KeyError, ValueError):
        return None


def compact_when(period: str) -> str:
    """A period in as few characters as its resolution allows: ``2015-2019``, ``201801-201808``, ``20210608``."""
    start, end = manage_time_interval(period)
    stop = end + pd.Timedelta(1, "ns")
    if _at(start, "year") and _at(stop, "year"):
        last = stop.year - 1
        return f"{start.year}" if last == start.year else f"{start.year}-{last}"
    if _at(start, "month") and _at(stop, "month"):
        last = stop - pd.Timedelta(days=1)
        first = start.strftime("%Y%m")
        return first if last.strftime("%Y%m") == first else f"{first}-{last:%Y%m}"
    if _at(start, "day") and _at(stop, "day"):
        last = stop - pd.Timedelta(days=1)
        first = start.strftime("%Y%m%d")
        return first if last.strftime("%Y%m%d") == first else f"{first}-{last:%Y%m%d}"
    return f"{start:%Y%m%dT%H%M}-{end:%Y%m%dT%H%M}"


def _at(t: pd.Timestamp, unit: str) -> bool:
    """Whether ``t`` falls on the start of a ``unit``."""
    if t != t.normalize():
        return False
    if unit == "day":
        return True
    if unit == "month":
        return t.day == 1
    return t.day == 1 and t.month == 1


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9+.-]+", "-", str(text)).strip("-")


def _climategraph_version() -> str:
    try:
        return package_version("ClimateGraph")
    except PackageNotFoundError:
        return "unknown"


def _jsonable(value):
    """``value`` as JSON would give it back: tuples as lists, objects as text."""
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def _what_changed(stored: dict, current: dict) -> str:
    """The parameters that differ between two chains, as ``name: old → new``."""
    changes = []
    for old, new in zip(stored.get("chain", []), current["chain"], strict=False):
        if old.get("op") != new["op"]:
            break
        for name, (a, b) in _differences(old.get("params"), new["params"]).items():
            changes.append(f"{name}: {_short(a)} → {_short(b)}")
    if not changes:
        return "the steps before it changed"
    shown = changes[:3] + ([f"{len(changes) - 3} more"] if len(changes) > 3 else [])
    return "; ".join(shown)


def _differences(a, b, prefix: str = "") -> dict:
    if isinstance(a, dict) and isinstance(b, dict):
        out = {}
        for k in sorted(set(a) | set(b)):
            out.update(_differences(a.get(k), b.get(k), f"{prefix}{k}."))
        return out
    return {} if a == b else {prefix.rstrip("."): (a, b)}


def _short(value) -> str:
    text = (
        json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    )
    return text if len(text) <= 40 else text[:37] + "..."


def _files_changed(stored: dict, current: dict) -> str:
    """Which files of which source were added, removed or changed."""
    parts = []
    for source in sorted(set(stored) | set(current)):
        old = {f[0]: f[1:] for f in stored.get(source, [])}
        new = {f[0]: f[1:] for f in current.get(source, [])}
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        changed = sorted(p for p in set(old) & set(new) if old[p] != new[p])
        counts = [
            f"{len(paths)} file(s) {what}"
            for paths, what in ((added, "new"), (removed, "gone"), (changed, "changed"))
            if paths
        ]
        if counts:
            example = Path((changed or added or removed)[0]).name
            parts.append(f"{source}: {', '.join(counts)} (e.g. {example})")
    return "; ".join(parts) or "the files behind it changed"


def _writable(ds: xr.Dataset, content: dict) -> xr.Dataset:
    """A copy NetCDF can hold: no read encodings, odd attributes as JSON."""
    out = ds.copy()
    for var in out.variables.values():
        var.encoding = {}
        var.attrs = _flat_attrs(var.attrs)
    out.attrs = _flat_attrs(out.attrs)
    out.attrs[CONTENT] = json.dumps(content)
    return out


def _compressed(ds: xr.Dataset) -> dict:
    """zlib for every data variable: station series are mostly gaps."""
    return {var: {"zlib": True, "complevel": 1} for var in ds.data_vars}


def _flat_attrs(attrs: dict) -> dict:
    flat = {}
    for k, v in attrs.items():
        plain = isinstance(
            v, (str, int, float, np.integer, np.floating)
        ) and not isinstance(v, (bool, np.bool_))
        if plain:
            flat[k] = v
        else:
            flat[f"{JSON_PREFIX}{k}"] = json.dumps(v, default=str)
    return flat


def _restored(ds: xr.Dataset) -> xr.Dataset:
    """Attributes back to what they were before ``_writable``."""
    for var in ds.variables.values():
        var.attrs = _unflat_attrs(var.attrs)
    ds.attrs = {
        k: v for k, v in _unflat_attrs(ds.attrs).items() if k not in (MANIFEST, CONTENT)
    }
    return ds


def _unflat_attrs(attrs: dict) -> dict:
    out = {}
    for k, v in attrs.items():
        if k.startswith(JSON_PREFIX):
            out[k[len(JSON_PREFIX) :]] = json.loads(v)
        else:
            out[k] = v
    return out
