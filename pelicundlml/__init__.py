#
# Copyright (c) 2026 PelicunDLML contributors
# Copyright (c) 2018 Leland Stanford Junior University
# Copyright (c) 2018 The Regents of the University of California
#
# BSD 3-Clause License (see LICENSES/).
"""PelicunDLML: pelicun and the SimCenter Damage and Loss Model Library in one package.

Probabilistic Estimation of Losses, Injuries, and Community resilience Under
Natural hazard events, together with the DLML fragility, consequence and repair
model data (``pelicundlml.dlml``).
"""

from pelicundlml._version import DLML_UPSTREAM, PELICUN_UPSTREAM, __version__

name = 'pelicundlml'

__copyright__ = (
    'Copyright (c) 2018 Leland Stanford Junior University and The Regents of '
    'the University of California; Copyright (c) 2026 PelicunDLML contributors'
)
__license__ = 'BSD 3-Clause License'

__all__ = ['DLML_UPSTREAM', 'PELICUN_UPSTREAM', '__version__', 'name']
