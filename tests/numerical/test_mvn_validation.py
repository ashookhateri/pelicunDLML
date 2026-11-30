"""Independent validation of pelicundlml.compat.mvn (stage 5).

References that share no code with compat.mvn:

* EXACT-1D: for equicorrelated matrices (rho >= 0) the orthant/box probability
  reduces to a one-dimensional integral
      P = int phi(z) prod_i [Phi((b_i - sqrt(rho) z)/sqrt(1-rho))
                              - Phi((a_i - sqrt(rho) z)/sqrt(1-rho))] dz,
  evaluated with adaptive Gauss-Kronrod (scipy.integrate.quad, epsabs 1e-13).
* ORTHANT: P(X_i > 0, all i) for equicorrelation 1/2 is exactly 1/(n+1).
* MC: plain Monte Carlo with 4 million draws (standard error reported).

Acceptance is the same as the original MVNDST contract used throughout:
|p - ref| <= max(3 * error_reported, 2e-5), plus checks that the reported
error is not optimistic and that the result is bit-for-bit repeatable.
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import integrate
from scipy.stats import norm

from pelicundlml.compat import mvn

pytestmark = pytest.mark.skipif(mvn.BACKEND == 'legacy', reason='validates the public backend')


def _call(lo, up, R, **kw):
    n = len(lo)
    lo, up = np.asarray(lo, float), np.asarray(up, float)
    inf = np.full(n, 2.0)
    inf[np.isneginf(lo)] = 0
    inf[np.isposinf(up)] = 1
    inf[np.isneginf(lo) & np.isposinf(up)] = -1
    err, val, inform = mvn.mvndst(np.nan_to_num(lo, neginf=0), np.nan_to_num(up, posinf=0), inf,
                                  np.asarray(R)[np.tril_indices(n, -1)], **kw)
    return val, err, inform


def _exact_equi(lo, up, rho):
    s, t = np.sqrt(rho), np.sqrt(1 - rho)

    def f(z):
        return norm.pdf(z) * np.prod(norm.cdf((up - s * z) / t) - norm.cdf((lo - s * z) / t))

    return integrate.quad(f, -12, 12, epsabs=1e-13, epsrel=1e-12, limit=500)[0]


def _equi(n, rho):
    return np.full((n, n), rho) + np.eye(n) * (1 - rho)


def _ar1(n, phi):
    i = np.arange(n)
    return phi ** np.abs(i[:, None] - i[None, :])


def _random_corr(n, rng):
    A = rng.normal(size=(n, n))
    C = A @ A.T + 0.05 * np.eye(n)
    d = np.sqrt(np.diag(C))
    return C / np.outer(d, d)


DIMS = list(range(2, 11))


@pytest.mark.parametrize('n', DIMS)
@pytest.mark.parametrize('rho', [0.0, 0.25, 0.5, 0.9, 0.99])
def test_equicorrelated_vs_exact_integral(n, rho):
    rng = np.random.default_rng(100 * n + int(rho * 100))
    lo = rng.uniform(-2.0, 0.0, n)
    up = lo + rng.uniform(0.8, 3.0, n)
    ref = _exact_equi(lo, up, rho)
    val, err, _ = _call(lo, up, _equi(n, rho))
    assert abs(val - ref) <= max(3 * err, 2e-5), (val, ref, err)


@pytest.mark.parametrize('n', DIMS)
def test_orthant_half_correlation_is_one_over_n_plus_one(n):
    val, err, _ = _call(np.zeros(n), np.full(n, np.inf), _equi(n, 0.5))
    assert abs(val - 1 / (n + 1)) <= max(3 * err, 2e-5)


@pytest.mark.parametrize('n', [3, 5, 8, 10])
@pytest.mark.parametrize('kind', ['ar1_0.7', 'ar1_-0.6', 'random', 'block'])
def test_structured_matrices_vs_monte_carlo(n, kind):
    rng = np.random.default_rng(n)
    if kind.startswith('ar1'):
        R = _ar1(n, float(kind.split('_')[1]))
    elif kind == 'random':
        R = _random_corr(n, rng)
    else:
        R = np.eye(n)
        h = n // 2
        R[:h, :h] = _equi(h, 0.8)
        R[h:, h:] = _equi(n - h, 0.3)
    lo = rng.uniform(-1.5, 0.0, n)
    up = lo + rng.uniform(1.0, 3.0, n)
    val, err, _ = _call(lo, up, R)
    # 4 million draws in chunks of 250 000 (bounded memory)
    gen, total, hits = np.random.default_rng(999), 4_000_000, 0
    for _ in range(total // 250_000):
        x = gen.multivariate_normal(np.zeros(n), R, size=250_000, method='cholesky')
        hits += int(np.count_nonzero(np.all((x > lo) & (x < up), axis=1)))
    p = hits / total
    se = np.sqrt(p * (1 - p) / total)
    assert abs(val - p) <= 4.5 * se + max(3 * err, 2e-5), (val, p, se, err)


@pytest.mark.parametrize('n', [3, 6, 10])
@pytest.mark.parametrize('eps', [1e-4, 1e-8, 1e-12])
def test_near_singular_equicorrelation(n, eps):
    rho = 1 - eps
    lo = np.linspace(-1.0, -0.2, n)
    up = np.linspace(0.6, 1.5, n)
    ref = _exact_equi(lo, up, rho)
    val, err, inform = _call(lo, up, _equi(n, rho))
    assert np.isfinite(val) and np.isfinite(err) and inform in (0, 1)
    assert abs(val - ref) <= max(3 * err, 5e-5), (val, ref, err)


def test_exactly_singular_duplicate_variable():
    # X3 == X1: probability equals the bivariate box with the tighter limits
    R = np.array([[1, 0.4, 1.0], [0.4, 1, 0.4], [1.0, 0.4, 1]])
    lo, up = np.array([-1.0, -0.5, -0.3]), np.array([1.2, 1.0, 2.0])
    val, err, _ = _call(lo, up, R)
    ref, _, _ = _call(np.array([-0.3, -0.5]), np.array([1.2, 1.0]), R[:2, :2])
    assert abs(val - ref) <= max(3 * err, 2e-5)


@pytest.mark.parametrize('n', [4, 8])
def test_convergence_with_point_budget(n):
    rng = np.random.default_rng(42)
    lo = rng.uniform(-2.0, 0.0, n)
    up = lo + rng.uniform(0.8, 3.0, n)
    ref = _exact_equi(lo, up, 0.4)
    errs, devs = [], []
    for maxpts in (2_000, 20_000, 200_000, 2_000_000):
        val, err, _ = _call(lo, up, _equi(n, 0.4), maxpts=maxpts)
        errs.append(err)
        devs.append(abs(val - ref))
        assert abs(val - ref) <= max(3 * err, 1e-7)
    assert errs[-1] < errs[0] / 10  # error estimate shrinks with the budget
    assert devs[-1] < 1e-5


def test_reported_error_is_not_optimistic():
    # over many problems, the true deviation exceeds the reported error rarely
    rng = np.random.default_rng(7)
    ratios = []
    for _ in range(200):
        n = int(rng.integers(3, 11))
        rho = float(rng.uniform(0, 0.95))
        lo = rng.uniform(-2.0, 0.0, n)
        up = lo + rng.uniform(0.5, 3.0, n)
        val, err, _ = _call(lo, up, _equi(n, rho))
        ratios.append(abs(val - _exact_equi(lo, up, rho)) / max(err, 1e-12))
    assert np.mean(np.asarray(ratios) > 1.0) < 0.05  # err is a ~3.5-sigma bound


def test_bitwise_repeatable_and_order_independent_of_calls():
    rng = np.random.default_rng(5)
    R = _random_corr(7, rng)
    lo, up = rng.uniform(-1, 0, 7), rng.uniform(0.5, 2, 7)
    first = _call(lo, up, R)
    for _ in range(3):
        _call(rng.uniform(-1, 0, 7), rng.uniform(0.5, 2, 7), R)  # unrelated calls in between
        assert _call(lo, up, R) == first


def test_smooth_in_limits_for_finite_differences():
    # the fixed-budget lattice makes P(b) smooth: central differences of a
    # 5-D probability agree with the exact derivative of the 1-D reference
    n, rho = 5, 0.3
    lo = np.full(n, -1.0)
    up = np.full(n, 1.0)
    h = 1e-4
    d = []
    for s in (+1, -1):
        u = up.copy()
        u[0] += s * h
        d.append(_call(lo, u, _equi(n, rho))[0])
    fd = (d[0] - d[1]) / (2 * h)
    u1, u2 = up.copy(), up.copy()
    u1[0] += h
    u2[0] -= h
    ref = (_exact_equi(lo, u1, rho) - _exact_equi(lo, u2, rho)) / (2 * h)
    assert abs(fd - ref) < 1e-3 * abs(ref) + 1e-4
