# Splitting processing from rendering

ClimateGraph re-reads terabytes to redraw a legend. That is literal: change
`ylabel` and re-run, and every byte is read again. Nothing persists between
runs — `save_to` and `save_resampled_to` write files nothing reads back,
`ReadSpec.cache_dir` is threaded through and read by no reader, and
`Data._resample_cache` is in-memory and dies with the process.

Measured on a real run: ~87% storage, ~0.2% resampling, ~6% plotting.

The plan is three CLI verbs — `cg process`, `cg graph`, and `cg run` which is
both — with processed data written in a form `graph` can consume directly.

This document settles the design. It is ordered by dependency: **A0, A1 and
A4 come first because everything else sits on them.** If the plan cannot be
derived, users must hand-write it. If the artifact cannot describe itself,
`graph` draws wrong numbers silently. If a run cannot tell whether an
artifact is current, `cg run` recomputes everything and the split buys
nothing.

---

## A0. One plan, two front ends, several consumers

### The config already says everything

The work a run will do is fully knowable before any data is read. The parser
sees every `data:`, `domains:` and `plots:` block at once, and each plot
declares exactly which variables, which window, which domain and which
reductions it needs. **The op chain is therefore derived, not authored.**

So the shape is a compiler:

```
            control file                      (source)
                 |
      +----------+-----------+
      |                      |
 declarative form      explicit op form       (two front ends)
      |                      |
      +----------+-----------+
                 |
              the plan                        (one IR: a DAG of ops)
                 |
      +----------+-----------+------------+
      |          |           |            |
   process     graph       stats        ...  (consumers)
```

**Both front ends are first class.** Today's declarative YAML keeps working
unchanged — it is a well-structured instruction set and there is no reason to
make anyone rewrite it. The explicit form exists for the cases derivation
cannot serve: a data-only job with no `plots:` to derive from, and a user who
wants to pin the processing order themselves.

They converge on the same IR. The explicit form is not a special case bolted
on; it is authoring the IR directly and skipping the derivation.

### Why derivation beats hand-authoring for the common case

Because the planner sees **all** plots at once, it can share work between
them. Two plots over the same dataset, domain, timestep and variables are one
processed artifact, not two. A hand-written per-dataset chain cannot express
that, because it does not know what the other plots want.

There is already an in-miniature version of this: `Custom._prep_key`
([plots.py](../../ClimateGraph/plot/plots.py)) memoizes
`(dataset, var, time, unit, x, dim_reduce)` so several subplots of one figure
do not each recompute the same array. The planner is that same key lifted
from one figure to the whole run.

### Choosing where to materialise

A node is worth writing to disk when it is **expensive** and **shared**, or
when the user said so.

The cost shape is known and lopsided, which makes the heuristic easy: cut
*after* the last transform shared across outputs and *before* the first
per-output one. Everything upstream of the cut is the ~87%; everything
downstream is the ~6%.

Open: whether the heuristic is enough, or whether `process` needs an explicit
`save` op in the derived path too. **Recommendation: derive the default, let
the explicit form override it**, so the common case needs no thought and the
pathological case is still reachable.

### Consequences for the rest of this document

- The op vocabulary (A3) is an **IR**, not user-facing syntax. It still has
  to be defined precisely, but it is defined for the compiler's benefit, and
  only the explicit front end exposes it.
- A plan's leaves are **outputs**, not figures. `stats` will consume the same
  plan, so nothing in the IR may assume the consumer draws.

---

## A1. The artifact contract

### The forcing constraint: units are not in the data

A dataset's units live in exactly one place — `Data._vars[var]["unit"]`,
built by `normalize_vars`
([dataset_utils.py:196](../../ClimateGraph/utils/dataset_utils.py#L196)) and
read through `Data.var_unit`
([data.py:210](../../ClimateGraph/data/data.py#L210)). They are **never**
written onto the `xr.DataArray`, and there is no CF `units` attribute.

That survives today only because one process holds the `Data` object from
read to draw. It stops surviving the moment data is written to disk and read
back by a second process.

The failure is silent. `change_unit`
([dataset_utils.py:291](../../ClimateGraph/utils/dataset_utils.py#L291))
early-returns when either side is `None`:

```python
if src_unit is None or dst_unit is None:
    log.info(...)        # INFO, not WARNING
    return xa
```

A processed file whose units were lost converts nothing, logs at INFO, and
plots wrong numbers under a correct-looking axis label. No exception, no
warning. **This is the thing the artifact format exists to prevent.**

### What it must carry

Per variable: canonical name, `unit`, the `operation` that produced it if any
(a composed variable is not reproducible once its inputs are gone), and the
dataset it came from.

Per artifact: the ordered op chain (what `graph` must not redo), the scope it
covers (A5), the fingerprint manifest (A4), the writer version (a bug fix
must invalidate what the bug produced) and a schema version (so a future
reader understands an old artifact).

### Where it lives

**One JSON-encoded attribute**, `climategraph`. Verified round-tripping
through the netcdf4 engine: written as a string, `json.loads` returns the
nested structure unchanged. One thing to version, one thing to look for, and
it can express the op chain — which a flattened `cg_unit_PM25`, `cg_op_0`, …
cannot.

```json
{
  "schema": 1,
  "writer": "0.5.0",
  "dataset": "WRF",
  "vars": {
    "PM25":   {"unit": "ug/m**3", "operation": null},
    "HumRel": {"unit": "percent", "operation": "100 * (Q2 * ...)"}
  },
  "applied": [
    {"op": "compose",  "vars": ["HumRel"]},
    {"op": "units",    "to": {"PM25": "ug/m**3"}},
    {"op": "domain",   "name": "centro"},
    {"op": "resample", "to": "day", "how": "mean"}
  ],
  "scope": {"start": "2015-01-01T00:00:00", "end": "2024-12-31T23:59:59",
            "domain": "centro"},
  "source": {"...": "see A4"}
}
```

`attrs["history"]`
([dataset_utils.py:59](../../ClimateGraph/utils/dataset_utils.py#L59)) is
already a Python list and does survive a netcdf4 round-trip, but it is prose
for humans and deviates from CF, which specifies a single string. It stays as
it is. **Do not parse `history`** — the machine-readable record is the
`climategraph` attr.

### How `graph` consumes it

The `processed` reader (A6) reconstructs `Data._vars` from
`climategraph.vars`, so `Data.var_unit` answers correctly and the whole plot
layer works unchanged. That is the point: **the plot layer must not learn
that processed data exists.**

`graph` then reads `applied` to decide what not to redo. Units are the easy
case — the recorded unit becomes `src_unit`, so a plot wanting something else
converts correctly because it knows where it is starting from.

### What this does not solve

A user can still point a hand-written `data:` block at a processed file and
re-declare its units wrongly. The artifact is self-describing, not
self-defending. **Recommendation: a declared unit contradicting the artifact
is an error**, with an explicit opt-out to force it — silently disagreeing
with the file is how this whole bug class comes back.

---

## A4. Fingerprint: is this artifact current?

`cg run` is only worth having if the second run skips the processing. That
needs "is this artifact still what the config asks for?", answered without
reading data.

### What determines an artifact

| input | why |
|---|---|
| resolved source paths, **after** glob expansion | `wrf-20*.nc` matching a new file changes the answer |
| each source's size and mtime | the content changed |
| the op chain, **in order** | `compose` then `resample` is not `resample` then `compose` |
| declared vars and units feeding those ops | changing `unit: degC` changes the values |
| writer version | a fix to a resampling bug must invalidate its output |

One `stat()` per source, no data read. Against a pipeline that is 87%
storage, free.

### Store the manifest, not a hash

```json
"source": {
  "paths": [{"path": "/data/wrf-2015.nc", "size": 8123456789,
             "mtime": 1699999999.0}, "..."],
  "n_paths": 3650,
  "ops": ["compose:HumRel", "units", "domain:centro", "resample:day:mean"],
  "writer": "0.5.0"
}
```

A hash is a compact equality check; a manifest is a **debuggable** one. On a
mismatch it can say *"365 source files, now 366"* or *"op chain differs at
step 2: resample:day → resample:hour"* rather than *"differs, recomputing"*.
On a run that takes hours, knowing why it redid the work is worth far more
than the bytes. Compare field by field, report the first difference.

### Why not just compare mtimes

Two holes. The **config** can change with no file changing — editing
`to: day` into `to: hour` leaves every mtime untouched. And glob expansion can
pick up files **older** than the artifact.

### mtime is a heuristic, not proof

Asymmetric failure:

- **mtime moved, content did not** — rsync, restore, `touch`. Costs time, not
  correctness. Acceptable.
- **content changed, mtime did not** — rare, but serves stale data silently,
  the same bug class as the units problem.

So: `--force` to recompute regardless, and an opt-in content-hash mode for
anyone who cannot trust their filesystem, off by default because hashing
terabytes defeats the purpose.

### The decision procedure

```
cg process:
    manifest = build_manifest(plan_node)      # stat only
    if artifact exists:
        stored = read climategraph.source
        if stored == manifest and not --force:
            log "reusing <path> (unchanged)"
            skip
        log the first differing field
    compute, write artifact with the manifest embedded
```

Log the reason on **both** branches. A run that silently decides to redo four
hours of work, or silently decides not to, is what users will stop trusting.

---

## Still to settle

A2 which operations move, A3 the IR's op vocabulary and ordering, A5 scope,
A6 the `processed` reader, A7 the `environment` block, A8 what this
supersedes. Drafted in the sprint plan.
