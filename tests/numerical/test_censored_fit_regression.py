"""Statistical regression: censored multivariate fitting, new MVN vs original MVNDST.

Reference: tests/numerical/data/censored_fit_legacy_mvndst.json, produced by
``pelicundlml.uq.fit_distribution_to_sample`` with the original Fortran
``mvndst`` (SciPy 1.15.3, default budget of 2000 points).

Finding recorded in docs/reports/R02: for 3+ variables the *original* estimate
itself moves by 2-4 % when only the MVNDST point budget changes (2000 / 20000 /
200000 points give median 1.0206 / 0.9968 / 1.0188 for the 3-variable case), because
BFGS differentiates a quasi-Monte-Carlo likelihood by finite differences. The
acceptance band below is that measured sensitivity, not a loosened tolerance:

* 2 variables (exact bivariate integral in both): relative difference <= 1e-6
* 3-4 variables: relative difference <= 5 % on medians and log-std, and
  absolute difference <= 0.05 on correlations.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from pelicundlml import uq

REF = json.loads((Path(__file__).parent / 'data' / 'censored_fit_legacy_mvndst.json').read_text())


def _samples():
    rng = np.random.default_rng(7)
    for n, rho, N in [(2, 0.6, 300), (3, 0.5, 400), (4, 0.3, 400)]:
        R = np.full((n, n), rho) + np.eye(n) * (1 - rho)
        z = rng.multivariate_normal(np.zeros(n), R, size=N)
        x = np.exp(0.4 * z)
        keep = np.all((x > 0.6) & (x < 1.9), axis=1)
        yield n, x[keep].T.copy(), int((~keep).sum())


@pytest.mark.parametrize('k', range(3))
def test_censored_fit_matches_original(k: int) -> None:
    n, sample, censored = list(_samples())[k]
    ref = REF[k]
    assert ref['n'] == n and ref['censored'] == censored
    theta, rho = uq.fit_distribution_to_sample(
        sample, ['lognormal'] * n, censored_count=censored, detection_limits=(0.6, 1.9)
    )
    theta, rho = np.asarray(theta), np.asarray(rho)
    t_ref, r_ref = np.asarray(ref['theta']), np.asarray(ref['rho_hat'])
    if n == 2:
        np.testing.assert_allclose(theta, t_ref, rtol=1e-6)
        np.testing.assert_allclose(rho, r_ref, rtol=1e-6, atol=1e-8)
    else:
        np.testing.assert_allclose(theta, t_ref, rtol=0.05)
        np.testing.assert_allclose(rho, r_ref, atol=0.05)
