"""Measurement system: detector noise and finite-precision digitisation.

These model the third part of a physical computer (interface, substrate, *measurement*). They
degrade the signal; they never interpret it.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray


def add_noise(
    signal: ArrayLike, std: float, rng: np.random.Generator
) -> NDArray[np.float64]:
    """Add white Gaussian detector noise with standard deviation ``std``."""
    x = np.asarray(signal, dtype=float)
    if std <= 0:
        return x.copy()
    return x + rng.normal(0.0, std, size=x.shape)


def quantise(signal: ArrayLike, bits: int, full_scale: float) -> NDArray[np.float64]:
    """Digitise ``signal`` with a uniform ``bits``-bit ADC spanning ``[-full_scale, full_scale]``.

    Values outside the range clip to the nearest code.
    """
    if bits < 1:
        raise ValueError("bits must be >= 1")
    if full_scale <= 0:
        raise ValueError("full_scale must be positive")
    x = np.asarray(signal, dtype=float)
    levels = 2**bits
    step = 2.0 * full_scale / levels
    codes = np.clip(np.floor((x + full_scale) / step), 0, levels - 1)
    return -full_scale + (codes + 0.5) * step
