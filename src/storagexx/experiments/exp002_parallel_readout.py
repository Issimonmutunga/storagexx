"""storagexx Experiment 002: many products in one medium, read out together.

Preregistered in ``docs/prereg-002-readout.md``. Question: can readout cost fall to at most
10 multiply-accumulates (MACs) per product while keeping at least 6 bits through drift?

* **K products at once.** 2K data carriers plus one shared reference pair drive one flat
  medium ``P = chi1 E + chi2 (1 + drift) E^2 + chi3 E^3``. Each product appears at its own sum
  frequency; the reference product measures the medium's current chi2 for all of them.
* **Fixed field budget.** The carrier amplitudes add up to ``field_budget``: more products
  means weaker carriers.
* **Collision-free carriers.** :func:`allocate` picks whole-hertz carriers so that no wanted
  readout bin is hit by any other second- or third-order mixing product, or by a carrier.
* **Readout.** ``digital``: the waveform is digitised and each bin read by a lock-in (or a
  shared FFT, whichever is cheaper; see :func:`digital_cost`). ``analog``: each bin is
  demodulated in analog parts (exact integral plus additive analog error), then digitised once.

Exploratory extras (not graded): carrier phase noise, carrier frequency error, weaker chi2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from itertools import combinations_with_replacement

import numpy as np

F_LO, F_HI = 5, 495  # whole hertz, below Nyquist for dt = 1e-3


# ---------- carrier allocation ----------------------------------------------------------------


def _products(freqs: np.ndarray, wanted_pairs: set[tuple[int, int]]) -> set[int]:
    """Every first-, second- and third-order mixing frequency of ``freqs`` (whole hertz),
    except the wanted sums ``f_i + f_j`` for ``(i, j)`` in ``wanted_pairs``."""
    n = len(freqs)
    out = set(int(f) for f in freqs)
    for i in range(n):
        for j in range(i, n):
            if (i, j) not in wanted_pairs:
                out.add(int(freqs[i] + freqs[j]))
            out.add(int(abs(freqs[i] - freqs[j])))
    f = freqs.astype(np.int64)
    if n:
        idx = np.array(list(combinations_with_replacement(range(n), 3)))
        a, b, c = f[idx[:, 0]], f[idx[:, 1]], f[idx[:, 2]]
        for s in (a + b + c, a + b - c, a - b + c, -a + b + c):
            out.update(np.abs(s).tolist())
    return out


def allocation_ok(freqs: list[int]) -> bool:
    """Carriers in pairs ``(freqs[2k], freqs[2k+1])``; the last pair is the reference."""
    f = np.asarray(freqs)
    if len(set(freqs)) != len(freqs) or f.min() < F_LO or f.max() > F_HI:
        return False
    pairs = {(2 * k, 2 * k + 1) for k in range(len(freqs) // 2)}
    wanted = [int(f[i] + f[j]) for i, j in sorted(pairs)]
    if len(set(wanted)) != len(wanted) or max(wanted) >= 500:
        return False
    return not (set(wanted) & _products(f, pairs))


def allocate(k: int, rng: np.random.Generator, tries: int = 1500, restarts: int = 12,
             chi3: bool = True) -> list[int] | None:
    """Greedy randomised allocation of ``k`` data pairs plus one reference pair (last).

    Each restart adds pairs one at a time, sampling up to ``tries`` candidate pairs for each.
    Returns the carriers, or ``None`` if every restart got stuck. ``chi3=False`` ignores
    third-order products (an ideal medium with no parasitic chi3; exploratory)."""
    check = allocation_ok if chi3 else allocation_ok_chi2
    for _ in range(restarts):
        freqs: list[int] = []
        for _ in range(k + 1):
            for _ in range(tries):
                a = int(rng.integers(F_LO, F_HI - F_LO))
                b = int(rng.integers(F_LO, min(F_HI, 499 - a) + 1))
                if check([*freqs, a, b]):
                    freqs += [a, b]
                    break
            else:
                break
        else:
            return freqs
    return None


def allocation_ok_chi2(freqs: list[int]) -> bool:
    """As :func:`allocation_ok`, ignoring third-order products."""
    f = np.asarray(freqs)
    if len(set(freqs)) != len(freqs) or f.min() < F_LO or f.max() > F_HI:
        return False
    pairs = {(2 * k, 2 * k + 1) for k in range(len(freqs) // 2)}
    wanted = [int(f[i] + f[j]) for i, j in sorted(pairs)]
    if len(set(wanted)) != len(wanted) or max(wanted) >= 500:
        return False
    others = set(int(x) for x in f)
    n = len(f)
    for i in range(n):
        for j in range(i, n):
            if (i, j) not in pairs:
                others.add(int(f[i] + f[j]))
            others.add(int(abs(f[i] - f[j])))
    return not (set(wanted) & others)


def max_k(rng: np.random.Generator, chi3: bool = True, limit: int = 250, **kw) -> tuple[int, list[int]]:
    """Largest K for which :func:`allocate` finds carriers (searching upwards)."""
    best: tuple[int, list[int]] = (0, [])
    k = 1
    while k <= limit:
        c = allocate(k, rng, chi3=chi3, **kw)
        if c is None:
            break
        best = (k, c)
        k += 1
    return best


# ---------- simulation ------------------------------------------------------------------------


@dataclass(frozen=True)
class Config:
    carriers: tuple[int, ...]  # data pairs, then the reference pair last
    chi: tuple[float, float, float] = (1.0, 0.2, 0.05)
    noise_std: float = 0.02
    adc_bits: int = 16
    field_budget: float = 14.8  # sum of all carrier amplitudes
    dt: float = 1e-3
    duration: float = 1.0
    n_trials: int = 200
    seed: int = 101
    readout: str = "digital"  # or "analog"
    analog_error: float = 0.0025  # analog: additive error, fraction of full scale
    phase_noise: float = 0.0  # rad / sqrt(s), independent random walk per carrier (exploratory)
    freq_error: float = 0.0  # fractional, per carrier per trial, normal (exploratory)

    @property
    def k(self) -> int:
        return len(self.carriers) // 2 - 1

    @property
    def amplitude(self) -> float:
        return self.field_budget / len(self.carriers)

    @property
    def n_samples(self) -> int:
        return int(round(self.duration / self.dt))


def digital_cost(k: int, n: int) -> float:
    """MACs per product: per-bin lock-ins or one shared real FFT, whichever is cheaper."""
    lockin = (n + 1) + (n + 1) / k + 1
    fft = 2 * n * math.log2(n) / k + 2
    return min(lockin, fft)


ANALOG_COST = 2.0  # scale and divide; the analog lock-in itself is not counted in MACs


OVERSAMPLE = 4  # physics at 4 kHz: third-order products reach ~1.5 kHz


def run(cfg: Config, drift: float = 0.0) -> np.ndarray:
    """Effective bits of each data product over ``cfg.n_trials`` random inputs.

    The medium's response is computed at ``OVERSAMPLE`` times the ADC rate, so mixing products
    above the ADC's Nyquist frequency exist. Digital readout puts an ideal anti-aliasing filter
    before the ADC (nothing above 500 Hz reaches it); analog readout integrates the full
    response. Detector noise is white, ``noise_std`` per ADC sample in the ADC's band."""
    rng = np.random.default_rng(cfg.seed)
    n, k, r = cfg.n_samples, cfg.k, cfg.amplitude
    m = n * OVERSAMPLE
    t = np.arange(n) * cfg.dt
    tos = np.arange(m) * cfg.dt / OVERSAMPLE
    f = np.asarray(cfg.carriers, dtype=float)
    amps = rng.uniform(-r, r, size=(cfg.n_trials, 2 * k))
    amps = np.concatenate([amps, np.full((cfg.n_trials, 2), r)], axis=1)  # reference pair
    freqs = f[None, :] * (1 + cfg.freq_error * rng.standard_normal((cfg.n_trials, len(f))))
    phase = 2 * np.pi * freqs[:, :, None] * tos[None, None, :]
    if cfg.phase_noise:
        dts = cfg.dt / OVERSAMPLE
        steps = cfg.phase_noise * math.sqrt(dts) * rng.standard_normal((cfg.n_trials, len(f), m))
        phase = phase + np.cumsum(steps, axis=2)
    e = np.einsum("tc,tcn->tn", amps, np.cos(phase))
    del phase
    c1, c2, c3 = cfg.chi
    p = c1 * e + c2 * (1 + drift) * e**2 + c3 * e**3
    noise = cfg.noise_std * rng.standard_normal((cfg.n_trials, n))

    sums = f[0::2] + f[1::2]  # readout bins, reference last
    ref = np.cos(2 * np.pi * sums[:, None] * t[None, :])  # nominal frequencies
    if cfg.readout == "digital":
        spec = np.fft.rfft(p, axis=1)
        spec[:, int(0.5 / cfg.dt * cfg.duration):] = 0.0  # ideal anti-aliasing filter
        p = np.fft.irfft(spec, n=m, axis=1)[:, ::OVERSAMPLE] + noise
        e_max = cfg.field_budget
        fs = abs(c1) * e_max + abs(c2) * 1.05 * e_max**2 + abs(c3) * e_max**3 + 4 * cfg.noise_std
        lsb = 2 * fs / 2**cfg.adc_bits
        p = np.clip(np.round(p / lsb) * lsb, -fs, fs)
        raw = 2.0 / n * p @ ref.T
    else:
        ref_os = np.cos(2 * np.pi * sums[:, None] * tos[None, :])
        raw = 2.0 / m * p @ ref_os.T + 2.0 / n * noise @ ref.T  # analog integral
        fs = abs(c2) * 1.25 * r * r  # largest demodulated product (with headroom)
        raw = raw + cfg.analog_error * fs * rng.standard_normal(raw.shape)
        lsb = 2 * fs / 2**cfg.adc_bits
        raw = np.clip(np.round(raw / lsb) * lsb, -fs, fs)
    est = r * r * raw[:, :k] / raw[:, k : k + 1]
    truth = amps[:, 0 : 2 * k : 2] * amps[:, 1 : 2 * k : 2]
    rmse = np.sqrt(np.mean((est - truth) ** 2, axis=0))
    with np.errstate(divide="ignore"):
        return np.log2(2 * r * r / (rmse * math.sqrt(12)))


def worst_bits(cfg: Config, drift: float = 0.05) -> float:
    """The preregistered score: worst product, worst of drift +/- ``drift``."""
    return float(min(run(cfg, d).min() for d in (-drift, drift)))


def held_out_bits(cfg: Config, seeds=(101, 102, 103), n_trials: int = 200) -> tuple[float, float]:
    """Mean and spread of :func:`worst_bits` over the held-out panel."""
    v = [worst_bits(replace(cfg, seed=s, n_trials=n_trials)) for s in seeds]
    return float(np.mean(v)), float(np.std(v))
