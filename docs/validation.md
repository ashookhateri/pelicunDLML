# Numerical validation (0.1.0rc1)

All figures below come from runs on 2026-11-30 (linux-aarch64); the raw
numbers are in `results/`.

## 1. compat.mvn against the original Fortran MVNDST
`tests/numerical/test_compat_mvn.py`, 120 stored reference cases produced with
SciPy 1.15.3 `scipy.stats._mvn.mvndst`: every case within
`max(3*error, 2e-5)`; largest difference 2.3e-4 (in a case where the Fortran
error estimate itself was of that order).

## 2. Independent validation (`tests/numerical/test_mvn_validation.py`)
References share no code with compat.mvn.

| Check | Reference | Result |
|---|---|---|
| Equicorrelated, n = 2..10, rho in {0, .25, .5, .9, .99} (45 cases) | exact 1-D Gauss-Kronrod integral | max |dev| 9.0e-5 (n=6); n=2 exact to 6e-17 |
| Orthant, rho = 1/2, n = 2..10 | 1/(n+1) exactly | pass |
| AR(1) +0.7 / -0.6, block, random matrices, n = 3,5,8,10 (16 cases) | Monte Carlo, 4e6 draws | all |z| small (e.g. 0.26, 1.27, 0.80) |
| Near-singular, rho = 1 - 1e-4 / 1e-8 / 1e-12, n = 3,6,10 | exact 1-D integral | max |dev| 4.6e-5, finite outputs |
| Exactly singular (duplicated variable) | equivalent 2-D problem | pass |
| Convergence, n = 8 | exact | dev 1.5e-5 -> 2.1e-6 -> 4.6e-8 -> 1.2e-8 for 2e3 -> 2e4 -> 2e5 -> 2e6 points |
| Error estimate calibration (200 random problems, n = 3..10) | exact | true error above estimate in < 5 % |
| Repeatability | itself | bit-identical results, independent of calls in between |
| Smoothness in the limits (central difference, n = 5) | exact derivative | rel. error < 1e-3 |

Acceptance is the original MVNDST contract `|p - ref| <= max(3*err, 2e-5)`
(5e-5 for near-singular); no tolerance was widened to make a test pass.

## Speed (py3.12, SciPy 1.15.3, same machine, `results/benchmark_py312_scipy1153.jsonl`)

| | Fortran (legacy) | compat.mvn (public) |
|---|---|---|
| `mvndst` n=2 / 5 / 10 | 0.01 / 0.5 / 8.5 ms | 0.23 / 4.7 / 10.8 ms |
| censored fit n=2 / 3 / 4 | 0.06 / 0.13 / 0.46 s | 0.10 / 0.51 / 0.84 s |

The Fortran routine stops early once its (random) error estimate is met, so it is
faster per call; compat.mvn always spends its fixed budget so that the fit's
objective is smooth and repeatable. On the stage-4 fit sample the Fortran
objective was noisy and the optimiser needed many more iterations (6.7 s vs
1.0 s); on the benchmark samples above the fit is 1.8-3.9x slower with
compat.mvn. Either way the cost is well below a second per fit.

## 3. Censored fit (`test_censored_fit_regression.py`)
2 variables: 4e-8 from the original. 3-4 variables: ~4 %, inside the original
routine's own 2-4 % spread under a change of point budget.

## 4. Example e7 (Hazus hurricane + flood) against real upstream
Upstream pelicun at the same commit, SciPy 1.15.3 (Fortran MVN) versus
pelicundlml (SciPy 1.15.3, public MVN), both with seed 42 and 1 000 realizations:
all 20 output files are **byte-identical** (only the log's timestamps differ),
and the warning list is identical. The single warning

    The damage model does not provide damage information for ...
    ['structural.107.RES1.FIA.two_floors.no_basement.a_zone']

is raised by upstream too and is documented in upstream's `test_e7.py` as
intentional (storm-surge component is loss-function driven). Not a porting
issue. Observation: in both packages the first run in a fresh state differs from
later runs with the same seed; to be reported upstream.

Reproduce: `tools/compare_e7_run.py <pelicun|pelicundlml> <outdir> <seed> <n>`.
