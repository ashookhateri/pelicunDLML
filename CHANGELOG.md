# Changelog

All notable changes to pelicunDLML. Versions follow PEP 440.

## 0.1.0rc1 -- 2026-11-30 (release candidate, NOT stable)

First release candidate. pelicun @ 6708a3b (3.11.0.dev0) and DLML v3.2 @ 869423b
merged into one distribution `pelicunDLML`, import name `pelicundlml`.

### Added
- `pelicundlml.compat.mvn`: pure NumPy/SciPy replacement for the private
  `scipy.stats._mvn.mvndst` removed in SciPy 1.16 (same signature and outputs;
  deterministic; fixed budget of 20 000 lattice points).
- `pelicundlml.compat.mvn.orthotope_probability`: accuracy-driven variant.
- `pelicundlml.compat.versions()` for bug reports.
- `PELICUNDLML_MVN_BACKEND=legacy|public` (legacy = original Fortran, SciPy < 1.16 only).
- `tests/numerical/`: Fortran-MVNDST reference values (120 cases), original
  censored-fit references (stored samples), and the independent MVN validation
  (`test_mvn_validation.py`, 85 tests: dimensions 2-10, equicorrelated / AR(1) /
  block / random matrices, near-singular and singular cases, convergence,
  reported-error calibration, bitwise repeatability, smoothness).
- Optional distributions `pelicundlml-legacy-pelicun` and `pelicundlml-legacy-dlml`
  for the old import names; `tools/check_legacy.py` runs the unmodified upstream
  pelicun suite against them.
- GitHub Actions CI (`.github/workflows/ci.yml`), `tools/run_matrix.py`,
  `tools/check_dist.py` (clean-venv wheel/sdist validation).
- Combined `pelicundlml` and `pelicundlml-dlml` console scripts.

### Changed (relative to upstream)
- Only mechanical renames listed in `PORTING.md`; no numerical assertion,
  data file or behaviour changed.
- SciPy no longer capped (upstream pinned `scipy<1.16` because of `_mvn`).

### Fixed in this release cycle
- Legacy `python -m pelicun` did nothing (the generated `__main__` copied the
  namespace but never called `main()`); now runs the CLI.
- `test_mvn_validation` Monte Carlo references drawn in chunks: drawing 4 million
  10-D samples at once was killed by the OOM killer under `pytest -n auto`
  (seen as 1-2 failures on py3.13/3.14). Tolerances unchanged.

### Known upstream issues (kept as upstream behaviour, to be reported)
- `uq.fit_distribution_to_sample` modifies its input array in place.
- With large MVN point budgets `_mvn_scale` can receive a non-PSD matrix and fail.
- With a fixed seed, the first DL calculation after a fresh state differs from
  the following runs (identically in upstream and here; cause not isolated yet)
  -- see `docs/validation.md`.

### Not yet supported
- Python 3.15 -- see `docs/python315.md`.
