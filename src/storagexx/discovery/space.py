"""Search space for the discovery engine: candidate Experiment 001 configurations.

A candidate holds only what an experimenter could choose: carrier frequencies, drive
amplitude, readout window and ADC resolution. The medium and environment are fixed by
:class:`storagexx.discovery.evaluate.Environment` and are not optimised.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

F_MIN, F_MAX = 5, 160  # Hz; 3*F_MAX stays below Nyquist at dt = 1 ms
DURATIONS = (0.5, 1.0, 2.0, 4.0)
DRIVE_MIN, DRIVE_MAX = 0.05, 4.0
BITS_MIN, BITS_MAX = 6, 16


@dataclass(frozen=True)
class Candidate:
    f1: int
    f2: int
    duration: float
    drive: float
    adc_bits: int

    def key(self) -> tuple:
        return (self.f1, self.f2, self.duration, round(self.drive, 4), self.adc_bits)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Candidate:
        return cls(
            f1=int(d["f1"]),
            f2=int(d["f2"]),
            duration=float(d["duration"]),
            drive=float(d["drive"]),
            adc_bits=int(d["adc_bits"]),
        )


def repair(c: Candidate) -> Candidate:
    """Clamp to bounds and enforce physical/readout constraints.

    * carriers distinct;
    * the readout window holds a whole number of cycles of ``f1 + f2``.
    """
    f1 = int(np.clip(c.f1, F_MIN, F_MAX))
    f2 = int(np.clip(c.f2, F_MIN, F_MAX))
    if f1 == f2:
        f2 = f2 + 1 if f2 < F_MAX else f2 - 1
    duration = min(DURATIONS, key=lambda d: abs(d - c.duration))
    if not float((f1 + f2) * duration).is_integer():
        f2 = f2 + 1 if f2 < F_MAX and f2 + 1 != f1 else f2 - 1
        if f2 == f1:
            f2 -= 1
    drive = float(np.clip(c.drive, DRIVE_MIN, DRIVE_MAX))
    bits = int(np.clip(c.adc_bits, BITS_MIN, BITS_MAX))
    return Candidate(f1, f2, duration, drive, bits)


def random_candidate(rng: np.random.Generator) -> Candidate:
    return repair(
        Candidate(
            f1=int(rng.integers(F_MIN, F_MAX + 1)),
            f2=int(rng.integers(F_MIN, F_MAX + 1)),
            duration=float(rng.choice(DURATIONS)),
            drive=float(math.exp(rng.uniform(math.log(DRIVE_MIN), math.log(DRIVE_MAX)))),
            adc_bits=int(rng.integers(BITS_MIN, BITS_MAX + 1)),
        )
    )


def mutate(c: Candidate, rng: np.random.Generator, rate: float = 0.4) -> Candidate:
    """Perturb each gene with probability ``rate`` (at least one gene always changes)."""
    genes = ["f1", "f2", "duration", "drive", "adc_bits"]
    chosen = [g for g in genes if rng.random() < rate] or [str(rng.choice(genes))]
    d = c.to_dict()
    for g in chosen:
        if g in ("f1", "f2"):
            d[g] = int(round(d[g] + rng.normal(0, 12)))
        elif g == "duration":
            i = DURATIONS.index(d[g]) + int(rng.choice([-1, 1]))
            d[g] = DURATIONS[int(np.clip(i, 0, len(DURATIONS) - 1))]
        elif g == "drive":
            d[g] = d[g] * math.exp(rng.normal(0, 0.35))
        else:
            d[g] = d[g] + int(rng.choice([-2, -1, 1, 2]))
    return repair(Candidate.from_dict(d))


def crossover(a: Candidate, b: Candidate, rng: np.random.Generator) -> Candidate:
    da, db = a.to_dict(), b.to_dict()
    return repair(Candidate.from_dict({k: (da[k] if rng.random() < 0.5 else db[k]) for k in da}))
