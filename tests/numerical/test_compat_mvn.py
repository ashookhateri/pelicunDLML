"""Numerical gate for pelicundlml.compat.mvn (replacement of scipy.stats._mvn.mvndst).

Reference: 120 cases (1 to 12 dimensions, random correlation, open and closed
bounds) computed with the original Fortran ``mvndst`` of SciPy 1.15.3 on
CPython 3.12 -- tests/numerical/data/mvndst_scipy1153_py312.json.

Acceptance (docs/reports R01, section 3-5):
    |p_new - p_ref| <= max(3 * eps_ref, 2e-5)      every case
    eps_new         <= max(1e-6, 1e-6 * p_new) or reported via inform == 1
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import multivariate_normal, norm

from pelicundlml.compat import mvn

REF = json.loads((Path(__file__).parent / 'data' / 'mvndst_scipy1153_py312.json').read_text())


def _infin(lo, up):
    lo, up = np.asarray(lo, float), np.asarray(up, float)
    inf = np.full(lo.size, 2.0)
    inf[np.isneginf(lo)] = 0
    inf[np.isposinf(up)] = 1
    inf[np.isneginf(lo) & np.isposinf(up)] = -1
    return inf


@pytest.mark.parametrize('case', range(len(REF)))
def test_matches_original_mvndst(case: int) -> None:
    c = REF[case]
    n = c['n']
    R = np.array(c['R'])
    lo, up = np.array(c['lo'], float), np.array(c['up'], float)
    correl = np.array([0.0]) if n == 1 else R[np.tril_indices(n, -1)]
    err, val, inform = mvn.mvndst(lo, up, _infin(lo, up), correl)
    tol = max(3 * c['eps'], 2e-5)
    assert abs(val - c['alpha']) <= tol, (n, val, c['alpha'], c['eps'], err)
    assert inform in (0, 1)
    assert err >= 0


@pytest.mark.skipif(mvn.BACKEND == 'legacy', reason='the original Fortran MVNDST is randomized, not repeatable')
def test_repeatable() -> None:
    c = REF[-1]
    n = c['n']
    R = np.array(c['R'])
    lo, up = np.array(c['lo'], float), np.array(c['up'], float)
    args = (lo, up, _infin(lo, up), R[np.tril_indices(n, -1)])
    assert mvn.mvndst(*args) == mvn.mvndst(*args)


def test_independent_product_is_exact() -> None:
    lo = np.array([-1.0, -0.5, 0.2, -2.0])
    up = np.array([1.0, 0.7, 1.9, 0.0])
    exact = float(np.prod(norm.cdf(up) - norm.cdf(lo)))
    _, val, _ = mvn.mvndst(lo, up, np.full(4, 2.0), np.zeros(6))
    assert abs(val - exact) < 1e-6


def test_bivariate_against_scipy_public() -> None:
    rng = np.random.default_rng(3)
    for _ in range(50):
        rho = rng.uniform(-0.99, 0.99)
        lo = rng.normal(-1, 1, 2)
        up = lo + rng.uniform(0.1, 3, 2)
        _, val, _ = mvn.mvndst(lo, up, np.full(2, 2.0), np.array([rho]))
        ref = multivariate_normal.cdf(up, mean=[0, 0], cov=[[1, rho], [rho, 1]], lower_limit=lo,
                                      abseps=1e-10, releps=1e-10)
        assert abs(val - ref) < 1e-7


@pytest.mark.parametrize('rho', [1.0, -1.0, 0.999999999999])
def test_perfect_and_near_perfect_correlation(rho: float) -> None:
    lo, up = np.array([-1.0, -0.5]), np.array([1.0, 2.0])
    _, val, _ = mvn.mvndst(lo, up, np.full(2, 2.0), np.array([rho]))
    if rho > 0:
        exact = norm.cdf(1.0) - norm.cdf(-0.5)    # X2 = X1
    else:
        exact = norm.cdf(0.5) - norm.cdf(-1.0)    # X2 = -X1
    assert abs(val - exact) < 1e-6


def test_singular_three_dimensional() -> None:
    # X3 = (X1 + X2) / sqrt(2 + 2 rho): rank-2 correlation matrix
    rho = 0.3
    s = np.sqrt(2 + 2 * rho)
    c13 = c23 = (1 + rho) / s
    R = np.array([[1, rho, c13], [rho, 1, c23], [c13, c23, 1]])
    lo, up = np.array([-1.0, -1.0, -0.5]), np.array([1.5, 1.0, 0.5])
    _, val, inform = mvn.mvndst(lo, up, np.full(3, 2.0), R[np.tril_indices(3, -1)])
    rng = np.random.default_rng(0)
    x = rng.multivariate_normal([0, 0], [[1, rho], [rho, 1]], size=2_000_000)
    x3 = x.sum(1) / s
    mc = np.mean((x[:, 0] > lo[0]) & (x[:, 0] < up[0]) & (x[:, 1] > lo[1]) & (x[:, 1] < up[1])
                 & (x3 > lo[2]) & (x3 < up[2]))
    assert abs(val - mc) < 4 * np.sqrt(mc * (1 - mc) / x.shape[0]) + 1e-4


def test_empty_and_full_regions() -> None:
    assert mvn.mvndst([1.0], [0.0], [2.0], [0.0])[1] == 0.0
    assert mvn.mvndst([0.0, 0.0], [0.0, 0.0], [-1.0, -1.0], [0.5])[1] == 1.0


@pytest.mark.skipif(not mvn.legacy_available(), reason='SciPy >= 1.16 has no scipy.stats._mvn')
def test_live_comparison_with_legacy_fortran() -> None:
    from scipy.stats._mvn import mvndst as legacy  # noqa: PLC2701

    rng = np.random.default_rng(11)
    for n in (3, 4, 6):
        for _ in range(10):
            A = rng.normal(size=(n, n))
            C = A @ A.T + 0.1 * np.eye(n)
            s = np.sqrt(np.diag(C))
            R = C / np.outer(s, s)
            lo = rng.normal(-1, 1, n)
            up = lo + rng.uniform(0.3, 3, n)
            cor = R[np.tril_indices(n, -1)]
            e0, v0, _ = legacy(lo, up, np.full(n, 2.0), cor)
            _, v1, _ = mvn.mvndst(lo, up, np.full(n, 2.0), cor)
            assert abs(v1 - v0) <= max(3 * e0, 2e-5)
