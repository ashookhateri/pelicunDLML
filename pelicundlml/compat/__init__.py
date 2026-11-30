#
# Copyright (c) 2026 PelicunDLML contributors. BSD 3-Clause License (see LICENSES/).
"""pelicundlml.compat -- the single place that knows about dependency versions.

Everything that differs between SciPy, NumPy or pandas releases lives here, so
the scientific modules (ported unchanged from pelicun and DLML) never test a
version number themselves.

* :mod:`pelicundlml.compat.mvn` -- ``mvndst`` without ``scipy.stats._mvn``
  (removed in SciPy 1.16).
* :func:`versions` -- the versions in use, for logs and bug reports.

The legacy import names ``pelicun`` and ``dlml`` are *not* provided here; they
are separate optional distributions (``pelicundlml-legacy-pelicun``,
``pelicundlml-legacy-dlml``) so that pelicundlml never shadows an installed pelicun.
"""

from __future__ import annotations

import platform
import sys
from importlib import metadata

from pelicundlml.compat import mvn

__all__ = ['mvn', 'versions']


def versions() -> dict[str, str]:
    """Versions of Python, pelicundlml and the numerical stack, plus the MVN backend."""
    out = {'python': sys.version.split()[0], 'platform': platform.platform()}
    for dist in ('pelicundlml', 'numpy', 'scipy', 'pandas', 'numexpr', 'jsonschema'):
        try:
            out[dist] = metadata.version(dist)
        except metadata.PackageNotFoundError:
            out[dist] = 'not installed'
    out['mvn_backend'] = mvn.BACKEND
    return out
