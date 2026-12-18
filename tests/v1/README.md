# v1 fixtures

v1 control files and the results v1 computed from them, frozen before v1 was removed.

- `configs/`, `examples/`: v1 files that `ClimateGraph migrate` is tested on (`examples/` are the v1 copies of `docs/examples/configs/`).
- `frozen.json`: figures per plot and source reads, as v1 counted and read them.
- `parity.npz`: the series v1 drew for `configs/test-definition.yaml` and `examples/custom.yaml`.

Used by `tests/test_config/test_migrate.py`, `tests/test_products/test_parity.py` and `tests/test_v2_data/test_source.py`.
