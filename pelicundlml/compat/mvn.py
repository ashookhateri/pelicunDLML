#
# Copyright (c) 2026 PelicunDLML contributors
# Copyright (c) 2018 Leland Stanford Junior University
# Copyright (c) 2018 The Regents of the University of California
#
# This file is part of pelicundlml, a derivative of pelicun. BSD 3-Clause License
# (see LICENSES/).
"""Multivariate normal probability of a hyper-rectangle, without private SciPy.

pelicun 3.x imported ``mvndst`` from ``scipy.stats._mvn`` -- a private Fortran
module (Genz's MVNDST) that SciPy removed in 1.16.0. This module provides a
drop-in ``mvndst`` with the *same signature and return convention* so that
``pelicundlml.uq`` keeps its upstream code unchanged:

    error, value, inform = mvndst(lower, upper, infin, correl,
                                  maxpts=None, abseps=1e-6, releps=1e-6)

``infin[i]`` follows Genz's convention: ``< 0`` -> (-inf, inf); ``0`` ->
(-inf, upper]; ``1`` -> [lower, inf); ``2`` -> [lower, upper]. ``correl`` is the
strict lower triangle of the correlation matrix in row order (the order of
``numpy.tril_indices(n, -1)``).

Method (public NumPy/SciPy only)
--------------------------------
* dimensions unbounded on both sides are integrated out exactly (as MVNDST does);
* 1 dimension: exact, ``Phi(b) - Phi(a)`` evaluated in the numerically safe tail;
* 2 dimensions: one-dimensional adaptive Gauss-Kronrod integral of the
  conditional probability (``scipy.integrate.quad``), error from ``quad``;
  rho = +-1 handled in closed form;
* 3+ dimensions: Genz (1992) separation of variables with Genz-Bretz variable
  ordering, randomized rank-1 (Richtmyer) lattice rules, 10 independent random
  shifts; the error is 3.5 standard errors of the shift means (the confidence
  level MVNDST reports). ``mvndst`` uses a *fixed* budget (``maxpts``, default
  ``DEFAULT_MAXPTS``) so that results are smooth in the inputs, like the
  original; ``orthotope_probability`` doubles the points until
  ``error <= max(abseps, releps * value)`` (accuracy-driven API);
* singular or near-singular correlation (pivot < ``1e-10``): the dependent
  variable becomes an exact indicator constraint, as in Genz-Bretz.

The random shifts come from a fixed seed, so a call is exactly repeatable
(MVNDST was not: its internal generator kept state between calls).

Set the environment variable ``PELICUNDLML_MVN_BACKEND=legacy`` to use SciPy's
private routine where it still exists (SciPy < 1.16) -- for regression
comparison only.
"""

from __future__ import annotations

import math
import os

import numpy as np
from scipy import integrate
from scipy.special import ndtr, ndtri

__all__ = ['BACKEND', 'legacy_available', 'mvndst', 'orthotope_probability']

_SEED = 20261130
#: fixed integration budget of ``mvndst`` (lattice points per call, all shifts).
#: The original Fortran default was 2000; 20000 gives errors ~3x smaller.
DEFAULT_MAXPTS = 20_000
_PIVOT_TOL = 1e-10
_PRIMES = np.array(
    [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71,
     73, 79, 83, 89, 97, 101, 103, 107, 109, 113, 127, 131, 137, 139, 149, 151,
     157, 163, 167, 173, 179, 181, 191, 193, 197, 199, 211, 223, 227, 229, 233,
     239, 241, 251, 257, 263, 269, 271, 277, 281, 283, 293, 307, 311, 313, 317,
     331, 337, 347, 349, 353, 359, 367, 373, 379, 383, 389, 397, 401, 409, 419,
     421, 431, 433, 439, 443, 449, 457, 461, 463, 467, 479, 487, 491, 499, 503],
    dtype=float,
)


def legacy_available() -> bool:
    """Return True if SciPy still ships the private ``scipy.stats._mvn``."""
    try:
        from scipy.stats import _mvn  # noqa: F401, PLC2701
    except ImportError:
        return False
    return True


BACKEND = os.environ.get('PELICUNDLML_MVN_BACKEND', 'public').strip().lower()
if BACKEND not in {'public', 'legacy'}:
    msg = f'PELICUNDLML_MVN_BACKEND must be "public" or "legacy", not {BACKEND!r}'
    raise ValueError(msg)
if BACKEND == 'legacy' and not legacy_available():
    msg = 'PELICUNDLML_MVN_BACKEND=legacy needs SciPy < 1.16 (scipy.stats._mvn)'
    raise ImportError(msg)


# --------------------------------------------------------------------- helpers
def _interval_prob(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Phi(b) - Phi(a), computed in the tail where it is accurate."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    upper_tail = a > 0  # both in the upper tail: use survival functions
    p = np.where(upper_tail, ndtr(-a) - ndtr(-b), ndtr(b) - ndtr(a))
    return np.clip(p, 0.0, 1.0)


def _bvn(a: np.ndarray, b: np.ndarray, rho: float, abseps: float) -> tuple[float, float]:
    """P(a1<X1<b1, a2<X2<b2) for a standard bivariate normal with correlation rho."""
    if abs(rho) >= 1.0 - 1e-15:
        if rho > 0:  # X2 = X1
            lo, hi = max(a[0], a[1]), min(b[0], b[1])
        else:  # X2 = -X1  ->  -b2 < X1 < -a2
            lo, hi = max(a[0], -b[1]), min(b[0], -a[1])
        return (float(_interval_prob(lo, hi)) if hi > lo else 0.0), 0.0
    if rho == 0.0:
        return float(_interval_prob(a[0], b[0]) * _interval_prob(a[1], b[1])), 0.0
    s = math.sqrt(1.0 - rho * rho)

    def f(x: float) -> float:
        return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi) * float(
            _interval_prob((a[1] - rho * x) / s, (b[1] - rho * x) / s)
        )

    lo = max(a[0], -40.0)
    hi = min(b[0], 40.0)
    if hi <= lo:
        return 0.0, 0.0
    val, err = integrate.quad(f, lo, hi, epsabs=min(abseps, 1e-12), epsrel=1e-10, limit=200)
    return float(min(max(val, 0.0), 1.0)), float(err)


def _genz(  # noqa: C901
    a: np.ndarray,
    b: np.ndarray,
    corr: np.ndarray,
    maxpts: int,
    abseps: float,
    releps: float,
    n_shifts: int = 10,
    *,
    adaptive: bool = False,
) -> tuple[float, float, int]:
    """Genz separation of variables with randomized lattice rules.

    With ``adaptive=False`` (the default, used by ``mvndst``) the number of
    lattice points is fixed by ``maxpts`` alone, so the same points are used for
    every call and the probability is a *smooth* function of the limits and the
    correlations. This matters: pelicun differentiates the censored likelihood
    by finite differences (BFGS), which needs a smooth, deterministic objective
    -- exactly what the original MVNDST provided with its fixed budget.
    """
    n = a.size
    # Genz-Bretz ordering: most constraining variables first (computed on the
    # fly during the Cholesky factorization).
    a, b, corr = a.copy(), b.copy(), corr.copy()
    L = np.zeros((n, n))
    for i in range(n):
        # choose, among the remaining variables, the one with the smallest
        # expected interval probability given the variables chosen so far
        best, best_p = i, np.inf
        for j in range(i, n):
            var = corr[j, j] - L[j, :i] @ L[j, :i]
            sd = math.sqrt(var) if var > _PIVOT_TOL else 0.0
            if sd > 0.0:
                p = float(_interval_prob(a[j] / sd, b[j] / sd))
                if p < best_p:
                    best, best_p = j, p
        if best != i:
            for arr in (a, b):
                arr[[i, best]] = arr[[best, i]]
            corr[[i, best], :] = corr[[best, i], :]
            corr[:, [i, best]] = corr[:, [best, i]]
            L[[i, best], :] = L[[best, i], :]
        var = corr[i, i] - L[i, :i] @ L[i, :i]
        L[i, i] = math.sqrt(var) if var > _PIVOT_TOL else 0.0
        for j in range(i + 1, n):
            L[j, i] = (corr[j, i] - L[j, :i] @ L[i, :i]) / L[i, i] if L[i, i] > 0 else 0.0

    rng = np.random.default_rng(_SEED)
    z = np.sqrt(_PRIMES[: max(n - 1, 1)])  # Richtmyer generator
    # lattice points per shift: fixed by the budget, or doubled until converged
    m = max(maxpts // n_shifts, 16) if not adaptive else 128
    used = 0
    while True:
        k = np.arange(1, m + 1)[:, None]
        means = np.empty(n_shifts)
        for s in range(n_shifts):
            shift = rng.random(z.size)
            w = np.abs(2.0 * np.mod(k * z + shift, 1.0) - 1.0)  # baker's transform
            y = np.zeros((m, n))
            f = np.ones(m)
            for i in range(n):
                t = y[:, :i] @ L[i, :i]
                if L[i, i] > 0.0:
                    d = ndtr((a[i] - t) / L[i, i])
                    e = ndtr((b[i] - t) / L[i, i])
                    f *= np.clip(e - d, 0.0, 1.0)
                    if i < n - 1:
                        u = d + w[:, i] * (e - d)
                        y[:, i] = ndtri(np.clip(u, 1e-300, 1 - 1e-16))
                else:  # singular direction: exact indicator constraint
                    f *= (t >= a[i]) & (t <= b[i])
            means[s] = f.mean()
        used += m * n_shifts
        value = float(means.mean())
        error = 3.5 * float(means.std(ddof=1)) / math.sqrt(n_shifts)
        converged = error <= max(abseps, releps * abs(value))
        if converged:
            return value, error, 0
        if not adaptive or used >= maxpts:
            return value, error, 1
        m *= 2


# --------------------------------------------------------------------- public
def mvndst(
    lower: np.ndarray,
    upper: np.ndarray,
    infin: np.ndarray,
    correl: np.ndarray,
    maxpts: int | None = None,
    abseps: float = 1e-6,
    releps: float = 1e-6,
) -> tuple[float, float, int]:
    """Drop-in replacement of ``scipy.stats._mvn.mvndst``: ``(error, value, inform)``."""
    lower = np.atleast_1d(np.asarray(lower, dtype=float))
    upper = np.atleast_1d(np.asarray(upper, dtype=float))
    infin = np.atleast_1d(np.asarray(infin)).astype(int)
    n = lower.size
    if BACKEND == 'legacy':
        from scipy.stats._mvn import mvndst as _legacy  # noqa: PLC2701, PLC0415

        kw = {'abseps': abseps, 'releps': releps}
        if maxpts is not None:
            kw['maxpts'] = maxpts
        e, v, inf = _legacy(lower, upper, infin.astype(float), np.atleast_1d(correl), **kw)
        return float(e), float(v), int(inf)

    a = np.where((infin == 1) | (infin == 2), lower, -np.inf)
    b = np.where((infin == 0) | (infin == 2), upper, np.inf)
    corr = np.eye(n)
    if n > 1:
        il = np.tril_indices(n, -1)
        corr[il] = np.asarray(correl, dtype=float)[: il[0].size]
        corr[(il[1], il[0])] = corr[il]
    if np.any(a > b):
        return 0.0, 0.0, 0
    keep = infin >= 0  # unbounded dimensions integrate to one
    a, b, corr = a[keep], b[keep], corr[np.ix_(keep, keep)]
    k = a.size
    if k == 0:
        return 0.0, 1.0, 0
    if k == 1:
        return 0.0, float(_interval_prob(a[0], b[0])), 0
    if k == 2:
        v, e = _bvn(a, b, float(corr[1, 0]), abseps)
        return e, v, 0
    if maxpts is None:
        maxpts = DEFAULT_MAXPTS
    v, e, inform = _genz(a, b, corr, int(maxpts), abseps, releps)
    return e, v, inform


def orthotope_probability(
    lower: np.ndarray, upper: np.ndarray, corr: np.ndarray, **kw: float
) -> tuple[float, float]:
    """Probability ``P(lower <= X <= upper)`` for X ~ N(0, corr): ``(value, error)``.

    ``lower``/``upper`` accept -inf/+inf (and NaN meaning unbounded).
    """
    lower = np.atleast_1d(np.asarray(lower, dtype=float)).copy()
    upper = np.atleast_1d(np.asarray(upper, dtype=float)).copy()
    lower[np.isnan(lower)] = -np.inf
    upper[np.isnan(upper)] = np.inf
    corr = np.atleast_2d(corr)
    n = lower.size
    infin = np.full(n, 2)
    infin[np.isneginf(lower)] = 0
    infin[np.isposinf(upper)] = 1
    infin[np.isneginf(lower) & np.isposinf(upper)] = -1
    correl = np.array([0.0]) if n == 1 else corr[np.tril_indices(n, -1)]
    if BACKEND == 'legacy':
        e, v, _ = mvndst(lower, upper, infin, correl, **kw)
        return v, e
    keep = infin >= 0
    a = np.where(infin == 0, -np.inf, lower)[keep]
    b = np.where(infin == 1, np.inf, upper)[keep]
    c = corr[np.ix_(keep, keep)]
    if a.size <= 2:
        e, v, _ = mvndst(lower, upper, infin, correl, **kw)
        return v, e
    v, e, _ = _genz(a, b, c, int(kw.get('maxpts', 10**6)), kw.get('abseps', 1e-6),
                    kw.get('releps', 1e-6), adaptive=True)
    return v, e
