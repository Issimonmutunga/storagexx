"""Search space for the discovery engine: candidate Experiment 001 configurations.

A candidate holds only what an experimenter could choose: carrier frequencies, drive
amplitude, readout window, ADC resolution and, optionally, a reference channel (two more
carriers carrying a known pair, used to divide out chi2 drift). The medium and environment are
fixed by :class:`storagexx.discovery.evaluate.Environment` and are not optimised.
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
    use_reference: bool = False
    fr1: int = 47
    fr2: int = 59
    ref_drive: float = 1.0

    def key(self) -> tuple:
        base = (self.f1, self.f2, self.duration, round(self.drive, 4), self.adc_bits)
        if not self.use_reference:
            return base
        return (*base, self.fr1, self.fr2, round(self.ref_drive, 4))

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
            use_reference=bool(d.get("use_reference", False)),
            fr1=int(d.get("fr1", 47) or 47),
            fr2=int(d.get("fr2", 59) or 59),
            ref_drive=float(d.get("ref_drive", 1.0) or 1.0),
        )


def _window_ok(fa: int, fb: int, duration: float) -> bool:
    return float((fa + fb) * duration).is_integer()


def _fix_pair(
    fa: int, fb: int, duration: float, taken: set[int], forbid_sum: int | None = None
) -> tuple[int, int]:
    """Clamp a carrier pair, keep it clear of ``taken`` and give its sum whole cycles.

    ``forbid_sum`` excludes one sum frequency (the other channel's readout).
    """
    fa = int(np.clip(fa, F_MIN, F_MAX))
    fb = int(np.clip(fb, F_MIN, F_MAX))
    while fa in taken:
        fa = fa + 1 if fa < F_MAX else F_MIN
    taken = taken | {fa}
    for step in range(0, 2 * (F_MAX - F_MIN)):
        cand = F_MIN + (fb - F_MIN + step) % (F_MAX - F_MIN + 1)
        if cand not in taken and _window_ok(fa, cand, duration) and fa + cand != forbid_sum:
            return fa, cand
    raise AssertionError("no valid carrier")  # unreachable for the bounds above


def repair(c: Candidate) -> Candidate:
    """Clamp to bounds and enforce physical/readout constraints.

    * all carriers distinct;
    * each readout window holds a whole number of cycles of its sum frequency;
    * data and reference readout frequencies differ.
    """
    duration = min(DURATIONS, key=lambda d: abs(d - c.duration))
    f1, f2 = _fix_pair(c.f1, c.f2, duration, set())
    drive = float(np.clip(c.drive, DRIVE_MIN, DRIVE_MAX))
    ref_drive = float(np.clip(c.ref_drive, DRIVE_MIN, DRIVE_MAX))
    bits = int(np.clip(c.adc_bits, BITS_MIN, BITS_MAX))
    fr1, fr2 = _fix_pair(c.fr1, c.fr2, duration, {f1, f2}, forbid_sum=f1 + f2)
    return Candidate(f1, f2, duration, drive, bits, bool(c.use_reference), fr1, fr2, ref_drive)


def _log_uniform(rng: np.random.Generator, lo: float, hi: float) -> float:
    return float(math.exp(rng.uniform(math.log(lo), math.log(hi))))


def random_candidate(rng: np.random.Generator) -> Candidate:
    return repair(
        Candidate(
            f1=int(rng.integers(F_MIN, F_MAX + 1)),
            f2=int(rng.integers(F_MIN, F_MAX + 1)),
            duration=float(rng.choice(DURATIONS)),
            drive=_log_uniform(rng, DRIVE_MIN, DRIVE_MAX),
            adc_bits=int(rng.integers(BITS_MIN, BITS_MAX + 1)),
            use_reference=bool(rng.random() < 0.5),
            fr1=int(rng.integers(F_MIN, F_MAX + 1)),
            fr2=int(rng.integers(F_MIN, F_MAX + 1)),
            ref_drive=_log_uniform(rng, DRIVE_MIN, DRIVE_MAX),
        )
    )


GENES = ["f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive"]


def mutate(c: Candidate, rng: np.random.Generator, rate: float = 0.3) -> Candidate:
    """Perturb each gene with probability ``rate`` (at least one gene always changes)."""
    chosen = [g for g in GENES if rng.random() < rate] or [str(rng.choice(GENES))]
    d = c.to_dict()
    for g in chosen:
        if g in ("f1", "f2", "fr1", "fr2"):
            d[g] = int(round(d[g] + rng.normal(0, 12)))
        elif g == "duration":
            i = DURATIONS.index(d[g]) + int(rng.choice([-1, 1]))
            d[g] = DURATIONS[int(np.clip(i, 0, len(DURATIONS) - 1))]
        elif g in ("drive", "ref_drive"):
            d[g] = d[g] * math.exp(rng.normal(0, 0.35))
        elif g == "use_reference":
            d[g] = not d[g]
        else:
            d[g] = d[g] + int(rng.choice([-2, -1, 1, 2]))
    return repair(Candidate.from_dict(d))


def crossover(a: Candidate, b: Candidate, rng: np.random.Generator) -> Candidate:
    da, db = a.to_dict(), b.to_dict()
    return repair(Candidate.from_dict({k: (da[k] if rng.random() < 0.5 else db[k]) for k in da}))
