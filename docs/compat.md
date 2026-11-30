# Compatibility

## `pelicundlml.compat`
The only module that knows about SciPy, NumPy and pandas versions.

* `pelicundlml.compat.mvn.mvndst` -- same signature and return value as the
  removed `scipy.stats._mvn.mvndst`; public SciPy/NumPy only.
* `pelicundlml.compat.mvn.orthotope_probability(lower, upper, corr)` -- accuracy-driven variant.
* `pelicundlml.compat.versions()` -- versions in use (logs, bug reports).
* `PELICUNDLML_MVN_BACKEND=legacy` -- use the original Fortran routine where SciPy < 1.16
  still has it (regression comparison only).

## Old import names (optional, separate distributions)

    pip install pelicundlml-legacy-pelicun   # import pelicun ...
    pip install pelicundlml-legacy-dlml      # import dlml ...

Each legacy module is a real file that copies the namespace of its pelicundlml
module. There is no import hook and no `sys.modules` manipulation.

* Do not install them next to the original `pelicun` or `simcenter-dlml`: they use the same import names.
* `mock.patch('pelicun.x.y')` patches the legacy copy only, not the implementation.
* `pelicun.base.pelicun_path` points to the `pelicundlml` folder (the data really live there).
