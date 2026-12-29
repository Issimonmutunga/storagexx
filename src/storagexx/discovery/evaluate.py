"""Evaluate a candidate configuration under a fixed, realistic environment.

Each evaluation runs the Experiment 001 pipeline four times:

1. **nominal** — environment noise, ADC and nonlinearities, calibrated at nominal chi2;
2. **drift +/-** — chi2 off by ``+/- drift`` with calibration left at nominal. In a resonant
   medium (``res_strength > 0``) the resonance also moves by ``+/- res_shift`` hertz; every
   sign combination is tried and the worst kept. The shift changes chi2 most near the peak, so
   a reference channel cancels it only where the drift is alike at both readouts;
3. **null control** — the same configuration in a linear medium (chi2 = 0).

The null control guards the search itself: a candidate whose readout still produces ``a*b``
without the chi2 medium would mean the software, not the physics, is multiplying. It can
never pass with the current linear decoder, but the check stays so future decoders cannot
quietly break the rule.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace

import numpy as np

from storagexx.discovery.space import Candidate
from storagexx.experiments.exp001_multiplication import Exp001Config, run


@dataclass(frozen=True)
class Environment:
    """The medium and measurement conditions candidates must cope with (not optimised)."""

    chi1: float = 1.0  # linear background response; consumes ADC dynamic range
    chi2: float = 0.2  # the computing nonlinearity
    chi3: float = 0.05  # parasitic third-order response
    noise_std: float = 0.02  # detector noise per sample
    drift: float = 0.05  # fractional chi2 drift between calibration and use
    # Resonant chi2: chi2(f) = chi2 * (1 + res_strength * Lorentzian(f; res_freq, res_linewidth)).
    # res_strength = 0 is a flat (non-dispersive) medium. res_shift is how far the resonance
    # may move between calibration and use (either direction).
    res_freq: float = 200.0
    res_linewidth: float = 20.0
    res_strength: float = 0.0
    res_shift: float = 0.0
    dt: float = 1e-3
    n_trials: int = 48
    seed: int = 0  # common random numbers: every candidate sees the same noise draws

    @property
    def chi(self) -> tuple[float, float, float]:
        return (self.chi1, self.chi2, self.chi3)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Environment:
        """Build from a stored dict, ignoring keys of retired models (e.g. ``dispersion``)."""
        known = cls.__dataclass_fields__
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass(frozen=True)
class Weights:
    """Scalarised fitness::

        (1 - drift) * bits + drift * min(bits, drift_bits)
            - latency * log2(duration) - energy * log2(energy)

    ``drift = 0`` optimises freshly calibrated precision; ``drift = 1`` (default) optimises the
    worst case under chi2 drift, i.e. the precision a deployed device could rely on.
    """

    latency: float = 0.5
    energy: float = 0.1
    drift: float = 1.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Evaluation:
    candidate: Candidate
    effective_bits: float
    drift_bits: float
    rmse: float
    latency: float
    energy: float
    decoder_macs: int
    collisions: int
    null_ratio: float
    null_control_ok: bool
    fitness: float
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["candidate"] = self.candidate.to_dict()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Evaluation:
        d = dict(d)
        d["candidate"] = Candidate.from_dict(d["candidate"])
        return cls(**d)


def _bits(x: float) -> float:
    return 60.0 if math.isinf(x) else float(x)  # cap "exact" for storage/plotting


def fitness(bits: float, drift_bits: float, latency: float, energy: float, w: Weights) -> float:
    robust = min(bits, drift_bits)
    return (
        (1.0 - w.drift) * bits
        + w.drift * robust
        - w.latency * math.log2(latency)
        - w.energy * math.log2(max(energy, 1e-12))
    )


def evaluate(c: Candidate, env: Environment, weights: Weights) -> Evaluation:
    base = Exp001Config(
        f1=float(c.f1),
        f2=float(c.f2),
        chi=env.chi,
        calibration_chi=env.chi,
        dt=env.dt,
        duration=c.duration,
        noise_std=env.noise_std,
        adc_bits=c.adc_bits,
        input_range=c.drive,
        n_trials=env.n_trials,
        seed=env.seed,
        res_freq=env.res_freq,
        res_linewidth=env.res_linewidth,
        res_strength=env.res_strength,
    )
    if c.use_reference:
        base = replace(base, ref_f1=float(c.fr1), ref_f2=float(c.fr2), ref_amp=c.ref_drive)
    nominal = run(base)
    drift_runs = [
        run(replace(base, chi2_drift=s * env.drift, res_shift=t * env.res_shift))
        for s in (-1, 1)
        for t in ((1, -1) if env.res_strength and env.res_shift else (0,))
    ]
    # Same decoder (calibrated in the real medium), but the chi2 term removed from the physics.
    null = run(replace(base, chi=(env.chi1, 0.0, env.chi3)))

    # RMS of the true products: what the error equals if nothing is decoded.
    rng = np.random.default_rng(env.seed)
    r = c.drive
    a, b = rng.uniform(-r, r, env.n_trials), rng.uniform(-r, r, env.n_trials)
    rms_product = float(np.sqrt(np.mean((a * b) ** 2)))
    null_ratio = null.stats.rmse / rms_product if rms_product > 0 else 1.0

    bits = _bits(nominal.stats.effective_bits)
    drift_bits = min(_bits(d.stats.effective_bits) for d in drift_runs)
    energy = nominal.mean_input_power * c.duration
    collisions = len(base.encoding.collisions())
    ok = null_ratio > 0.9  # decoded ~nothing without the chi2 medium
    fit = fitness(bits, drift_bits, c.duration, energy, weights) if ok else -1e9
    return Evaluation(
        candidate=c,
        effective_bits=bits,
        drift_bits=drift_bits,
        rmse=nominal.stats.rmse,
        latency=c.duration,
        energy=energy,
        decoder_macs=nominal.decoder_macs,
        collisions=collisions,
        null_ratio=null_ratio,
        null_control_ok=ok,
        fitness=fit,
        extra={"use_reference": c.use_reference},
    )
