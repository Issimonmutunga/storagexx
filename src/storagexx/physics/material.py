"""Material response: polarisation of linear and nonlinear media.

Implements the power-series constitutive relation from BLUEPRINT.md section 3::

    P = eps0 * (chi1 * E + chi2 * E**2 + chi3 * E**3 + ...)

The ``chi2`` term generates sum and difference frequencies (and second harmonics); the
``chi3`` term generates third harmonics and four-wave-mixing products. These are the
physical mechanisms by which the medium can create new states from its inputs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from storagexx.physics.fields import Mode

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


def quadratic_response(
    modes: Sequence[Mode],
    t: ArrayLike,
    gain: Callable[[float], float] | None = None,
) -> NDArray[np.float64]:
    """Second-order response ``E**2`` with a frequency-dependent gain per mixing product.

    For ``E = sum_i A_i cos(w_i t + p_i)``, ``E**2`` is exactly the sum of:

    * DC terms ``A_i**2 / 2``;
    * second harmonics ``A_i**2 / 2 * cos(2 w_i t + 2 p_i)``;
    * sum and difference terms ``A_i A_j cos((w_i +/- w_j) t + p_i +/- p_j)`` for ``i < j``.

    Each term is scaled by ``gain(f)`` at its own output frequency ``f`` (in hertz). With
    ``gain`` omitted (or constant 1) the result equals ``E**2`` to rounding. This is how a
    *dispersive* chi2, whose strength depends on the generated frequency, is modelled without
    the spectral leakage an FFT filter would introduce on a finite window.
    """
    t = np.asarray(t, dtype=float)
    g = gain or (lambda f: 1.0)
    out = np.zeros_like(t)
    two_pi = 2.0 * np.pi
    modes = list(modes)
    for i, mi in enumerate(modes):
        out += 0.5 * mi.amplitude**2 * g(0.0)
        out += 0.5 * mi.amplitude**2 * g(2 * mi.frequency) * np.cos(
            two_pi * 2 * mi.frequency * t + 2 * mi.phase
        )
        for mj in modes[i + 1 :]:
            amp = mi.amplitude * mj.amplitude
            f_sum = mi.frequency + mj.frequency
            f_diff = mi.frequency - mj.frequency
            out += amp * g(f_sum) * np.cos(two_pi * f_sum * t + mi.phase + mj.phase)
            out += amp * g(abs(f_diff)) * np.cos(two_pi * f_diff * t + mi.phase - mj.phase)
    return out
