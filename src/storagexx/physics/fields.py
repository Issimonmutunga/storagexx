"""Scalar field representations built from superposed oscillatory modes.

This is the simplest field model in the engine: a real scalar field at a point, written as a
sum of sinusoidal modes. It is enough to study superposition, interference and beating before
moving to full Maxwell (FDTD) simulations.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray


@dataclass(frozen=True)
class Mode:
    """One oscillatory mode: ``amplitude * cos(2*pi*frequency*t + phase)``.

    Attributes:
        frequency: Frequency in hertz (cycles per unit time).
        amplitude: Peak amplitude, in arbitrary field units.
        phase: Phase offset in radians.
    """

    frequency: float
    amplitude: float = 1.0
    phase: float = 0.0

    def __post_init__(self) -> None:
        if self.frequency < 0:
            raise ValueError("frequency must be non-negative")

    def evaluate(self, t: ArrayLike) -> NDArray[np.float64]:
        """Return the mode's field value at time(s) ``t``."""
        t = np.asarray(t, dtype=float)
        return self.amplitude * np.cos(2.0 * np.pi * self.frequency * t + self.phase)


def field(modes: Iterable[Mode], t: ArrayLike) -> NDArray[np.float64]:
    """Linear superposition of ``modes`` evaluated at time(s) ``t``."""
    t = np.asarray(t, dtype=float)
    total = np.zeros_like(t)
    for mode in modes:
        total = total + mode.evaluate(t)
    return total


def intensity(e: ArrayLike) -> NDArray[np.float64]:
    """Instantaneous intensity (up to a constant factor): ``E**2``.

    Intensity is quadratic in the field, so a detector measuring it already mixes modes.
    That makes readout part of the computation, not a neutral observer: keep it in mind
    when deciding where a result was actually produced.
    """
    e = np.asarray(e, dtype=float)
    return e * e
