"""Material response: polarisation of linear and nonlinear media.

Implements the power-series constitutive relation from BLUEPRINT.md section 3::

    P = eps0 * (chi1 * E + chi2 * E**2 + chi3 * E**3 + ...)

The ``chi2`` term generates sum and difference frequencies (and second harmonics); the
``chi3`` term generates third harmonics and four-wave-mixing products. These are the
physical mechanisms by which the medium can create new states from its inputs.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

EPSILON_0 = 8.8541878128e-12  # vacuum permittivity, F/m


def polarisation(
    e: ArrayLike,
    chi: Sequence[float] = (1.0,),
    *,
    eps0: float = 1.0,
) -> NDArray[np.float64]:
    """Polarisation ``P`` of a medium driven by field ``E``.

    Args:
        e: Electric field samples.
        chi: Susceptibilities ``(chi1, chi2, chi3, ...)``; the n-th entry multiplies ``E**n``.
        eps0: Permittivity scale. Defaults to 1 (natural units); pass :data:`EPSILON_0`
            for SI.

    Returns:
        Polarisation samples with the same shape as ``e``.
    """
    e = np.asarray(e, dtype=float)
    p = np.zeros_like(e)
    power = np.ones_like(e)
    for coefficient in chi:
        power = power * e
        if coefficient:
            p = p + coefficient * power
    return eps0 * p
