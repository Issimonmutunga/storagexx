"""Decoders: map measured signals back to numbers."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike


@dataclass
class LockInDecoder:
    """Linear lock-in readout of one frequency component.

    ``decode(s) = scale * (2/N) * sum_n s[n] * cos(2*pi*f*t_n)``

    This is a fixed linear functional of the measured signal: ``decode(x + y) ==
    decode(x) + decode(y)``. A linear map cannot form a product of two inputs that enter the
    signal additively, so if the decoded value equals ``a * b``, the multiplication happened
    upstream, in the medium. :func:`storagexx.interpretation.verification.is_linear` checks
    this property directly.

    Cost: ``N`` multiply-accumulates per readout, plus one scale multiply.
    """

    frequency: float
    dt: float
    n_samples: int
    scale: float = 1.0
    _reference: np.ndarray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        t = np.arange(self.n_samples) * self.dt
        self._reference = np.cos(2.0 * np.pi * self.frequency * t)
        cycles = self.frequency * self.n_samples * self.dt
        if abs(cycles - round(cycles)) > 1e-6:
            raise ValueError(
                "readout window must hold a whole number of cycles of the reference "
                f"({cycles:.4f} cycles); adjust duration or frequency"
            )

    def raw(self, signal: ArrayLike) -> float:
        """Projection onto the reference, before calibration scaling."""
        s = np.asarray(signal, dtype=float)
        if s.shape != (self.n_samples,):
            raise ValueError(f"expected {self.n_samples} samples, got {s.shape}")
        return float(2.0 / self.n_samples * (s @ self._reference))

    def decode(self, signal: ArrayLike) -> float:
        return self.scale * self.raw(signal)

    def calibrate(self, signal: ArrayLike, expected: float) -> float:
        """Set ``scale`` so that ``signal`` decodes to ``expected``; returns the new scale.

        Calibration uses one known input pair measured through the physical system. It is a
        single constant, so it cannot add multiplicative structure.
        """
        r = self.raw(signal)
        peak = float(np.max(np.abs(np.asarray(signal, dtype=float))))
        if abs(r) <= 1e-9 * max(peak, np.finfo(float).tiny):
            # Treat round-off as absence: dividing by it would amplify float noise.
            raise ValueError("calibration signal has no component at the reference frequency")
        self.scale = expected / r
        return self.scale

    @property
    def multiply_accumulates(self) -> int:
        return self.n_samples + 1
