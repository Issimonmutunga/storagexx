"""Encoders: map numerical inputs onto electromagnetic field configurations."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from storagexx.physics import Mode


@dataclass(frozen=True)
class AmplitudeEncoding:
    """Encode two signed numbers as the amplitudes of two carriers at fixed frequencies.

    ``a -> a * cos(2*pi*f1*t)`` and ``b -> b * cos(2*pi*f2*t)``. A negative input is a carrier
    with a phase of pi, which is the same thing as a negative amplitude.

    **Reference channel (optional).** With ``ref_f1``/``ref_f2`` set, a known pair
    ``(ref_amp, ref_amp)`` rides on two more carriers in the *same* field. The medium mixes it
    exactly like the data, so its product at ``ref_f1 + ref_f2`` measures the medium's current
    chi2 gain. Dividing by it cancels chi2 drift (see
    :class:`storagexx.interpretation.decoding.RatiometricDecoder`).

    The encoder is linear in each input and never forms ``a * b``: any product that appears
    downstream must come from the medium.
    """

    f1: float = 30.0
    f2: float = 42.0
    ref_f1: float | None = None
    ref_f2: float | None = None
    ref_amp: float = 1.0

    def __post_init__(self) -> None:
        freqs = self.carriers
        if any(f <= 0 for f in freqs) or len(set(freqs)) != len(freqs):
            raise ValueError("carrier frequencies must be positive and distinct")
        if (self.ref_f1 is None) != (self.ref_f2 is None):
            raise ValueError("set both reference frequencies or neither")
        if self.has_reference and self.sum_frequency == self.ref_sum_frequency:
            raise ValueError("data and reference readout frequencies must differ")

    @property
    def has_reference(self) -> bool:
        return self.ref_f1 is not None

    @property
    def carriers(self) -> tuple[float, ...]:
        if self.ref_f1 is None or self.ref_f2 is None:
            return (self.f1, self.f2)
        return (self.f1, self.f2, self.ref_f1, self.ref_f2)

    def encode(self, a: float, b: float) -> list[Mode]:
        modes = [Mode(self.f1, float(a)), Mode(self.f2, float(b))]
        if self.has_reference:
            modes += [Mode(self.ref_f1, self.ref_amp), Mode(self.ref_f2, self.ref_amp)]
        return modes

    @property
    def sum_frequency(self) -> float:
        """Frequency at which a chi2 medium places the ``a * b`` product term."""
        return self.f1 + self.f2

    @property
    def ref_sum_frequency(self) -> float | None:
        """Frequency of the reference product ``ref_amp**2``, if a reference is used."""
        return None if self.ref_f1 is None else self.ref_f1 + self.ref_f2

    def collisions(self, max_order: int = 3) -> list[tuple[int, ...]]:
        """Mixing products of order ``<= max_order`` that land on a readout frequency.

        Each entry is a coefficient vector over :attr:`carriers`, e.g. ``(3, 0)`` for
        ``3*f1``. The intended products (``f1 + f2`` for the data, ``ref_f1 + ref_f2`` for the
        reference) are excluded. Any entry contaminates a readout.
        """
        freqs = self.carriers
        k = len(freqs)
        targets = [(self.sum_frequency, (0, 1))]
        if self.has_reference:
            targets.append((self.ref_sum_frequency, (2, 3)))
        hits: list[tuple[int, ...]] = []
        for coeffs in itertools.product(range(-max_order, max_order + 1), repeat=k):
            order = sum(abs(c) for c in coeffs)
            if order == 0 or order > max_order:
                continue
            freq = abs(sum(c * f for c, f in zip(coeffs, freqs, strict=True)))
            for target, (i, j) in targets:
                intended = tuple(1 if n in (i, j) else 0 for n in range(k))
                if coeffs in (intended, tuple(-c for c in intended)):
                    continue
                if abs(freq - target) < 1e-9 and coeffs not in hits:
                    hits.append(coeffs)
        return hits
