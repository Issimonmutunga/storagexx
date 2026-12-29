"""Encoders: map numerical inputs onto electromagnetic field configurations."""

from __future__ import annotations

from dataclasses import dataclass

from storagexx.physics import Mode


@dataclass(frozen=True)
class AmplitudeEncoding:
    """Encode two signed numbers as the amplitudes of two carriers at fixed frequencies.

    ``a -> a * cos(2*pi*f1*t)`` and ``b -> b * cos(2*pi*f2*t)``. A negative input is a carrier
    with a phase of pi, which is the same thing as a negative amplitude.

    The encoder is linear in each input and never forms ``a * b``: any product that appears
    downstream must come from the medium.
    """

    f1: float = 30.0
    f2: float = 42.0

    def __post_init__(self) -> None:
        if self.f1 <= 0 or self.f2 <= 0 or self.f1 == self.f2:
            raise ValueError("carrier frequencies must be positive and distinct")

    def encode(self, a: float, b: float) -> list[Mode]:
        return [Mode(self.f1, float(a)), Mode(self.f2, float(b))]

    @property
    def sum_frequency(self) -> float:
        """Frequency at which a chi2 medium places the ``a * b`` product term."""
        return self.f1 + self.f2

    def collisions(self, max_order: int = 3) -> list[tuple[int, int]]:
        """Mixing products ``|m*f1 + n*f2|`` of order ``|m|+|n| <= max_order``, other than
        ``(1, 1)``, that land on the sum frequency. Any entry here contaminates readout."""
        target = self.sum_frequency
        hits = []
        for m in range(-max_order, max_order + 1):
            for n in range(-max_order, max_order + 1):
                if (m, n) in ((1, 1), (-1, -1)) or abs(m) + abs(n) > max_order or m == n == 0:
                    continue
                if abs(abs(m * self.f1 + n * self.f2) - target) < 1e-9:
                    hits.append((m, n))
        return hits
