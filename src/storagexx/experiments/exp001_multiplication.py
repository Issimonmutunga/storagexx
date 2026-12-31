"""storagexx Experiment 001 — emergent multiplication through electromagnetic interaction.

Question: can a nonlinear electromagnetic interaction encode, transform and recover the product
of two numbers, with the multiplication done by the medium rather than by the software around
it?

Pipeline (BLUEPRINT.md section 9):

1. **Encode** — ``a``, ``b`` become the amplitudes of carriers at ``f1``, ``f2``
   (:class:`~storagexx.interpretation.AmplitudeEncoding`, linear in each input).
2. **Interact** — the field drives a medium with ``P = chi1 E + chi2 E^2 + chi3 E^3``. The
   ``chi2`` cross term contains ``chi2 * a * b * cos(2*pi*(f1+f2)*t)``.
3. **Measure** — detector noise and a finite-precision ADC are applied to ``P(t)``.
4. **Decode** — a *linear* lock-in readout at ``f1 + f2``, scaled by one calibration constant
   (:class:`~storagexx.interpretation.LockInDecoder`).
5. **Verify** — compare with digital ``a * b`` over random inputs.

Controls that guard against fooling ourselves:

* **Linear-medium null control** (``chi2 = 0``): the same encoder and decoder must *fail*. If
  they still produced ``a * b``, the software would be doing the multiplication.
* **Decoder linearity check**: the decoder is tested to be a linear functional, which cannot
  create a product of additively combined inputs.
* **Carrier-collision control**: carriers chosen so a ``chi3`` product lands on ``f1 + f2``,
  showing why encoding design matters.

Run: ``python -m storagexx.experiments.exp001_multiplication [--trials N] [--seed S]``
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from storagexx.interpretation import (
    AmplitudeEncoding,
    ErrorStats,
    LockInDecoder,
    RatiometricDecoder,
    error_stats,
    is_linear,
)
from storagexx.physics import add_noise, polarisation, quadratic_response, quantise
from storagexx.physics import field as superpose


@dataclass(frozen=True)
class Exp001Config:
    """One configuration of Experiment 001. All quantities are in natural units."""

    f1: float = 30.0
    f2: float = 42.0
    chi: tuple[float, ...] = (0.0, 1.0, 0.0)
    calibration_chi: tuple[float, ...] | None = None  # medium seen at calibration; None = chi
    dt: float = 1e-3
    duration: float = 1.0
    noise_std: float = 0.0
    adc_bits: int | None = None
    input_range: float = 1.0
    n_trials: int = 200
    seed: int = 0
    # Reference channel: a known pair (ref_amp, ref_amp) sent alongside the data. When set,
    # readout is ratiometric and needs no separate calibration (calibration_chi is ignored).
    ref_f1: float | None = None
    ref_f2: float | None = None
    ref_amp: float = 1.0
    # Resonant (dispersive) chi2: a flat background plus Lorentzian peaks,
    #   chi2(f) = chi2 * (1 + sum_k R_k * L_k(f)),  L_k(f) = 1 / (1 - i (f - f_k) / w_k)
    # evaluated at each mixing product's output frequency. L_k is the complex response of a
    # driven, damped mode: peak 1 at f_k, half-width w_k. Each entry is (f_k, w_k, R_k).
    resonances: tuple[tuple[float, float, float], ...] = ()
    # Drift *after* calibration: the whole chi2 scales by (1 + chi2_drift), and resonance k
    # moves by shift_k hertz while its width and strength scale by (1 + width_k), (1 + strength_k).
    # One (shift_k, width_k, strength_k) per resonance; missing entries mean no drift.
    chi2_drift: float = 0.0
    res_drift: tuple[tuple[float, float, float], ...] = ()

    @property
    def resonant(self) -> bool:
        return any(r[2] for r in self.resonances)

    @property
    def resonance_drifts(self) -> bool:
        return self.resonant and any(any(d) for d in self.res_drift)

    def chi2_gain(self, f: float, drifted: bool = True) -> complex:
        """Complex chi2 response at output frequency ``f``, relative to the background chi2."""
        g = 1.0 + 0j
        for k, (f0, w, strength) in enumerate(self.resonances):
            if drifted and k < len(self.res_drift):
                shift, dw, ds = self.res_drift[k]
                f0, w, strength = f0 + shift, w * (1 + dw), strength * (1 + ds)
            g += strength / (1.0 - 1j * (f - f0) / w)
        return g * (1.0 + self.chi2_drift) if drifted else g

    @property
    def n_samples(self) -> int:
        return int(round(self.duration / self.dt))

    @property
    def encoding(self) -> AmplitudeEncoding:
        return AmplitudeEncoding(self.f1, self.f2, self.ref_f1, self.ref_f2, self.ref_amp)

    @property
    def has_reference(self) -> bool:
        return self.ref_f1 is not None


@dataclass(frozen=True)
class Exp001Result:
    config: Exp001Config
    stats: ErrorStats
    predicted_noise_rmse: float
    mean_input_power: float
    latency: float
    decoder_macs: int
    calibration_scale: float
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["config"]["chi"] = list(self.config.chi)
        return d


# --- pipeline -----------------------------------------------------------------------------


def _time(cfg: Exp001Config) -> np.ndarray:
    return np.arange(cfg.n_samples) * cfg.dt


def adc_full_scale(cfg: Exp001Config) -> float:
    """ADC range covering the largest possible ``|P|`` for inputs in range, plus noise headroom."""
    e_max = 2.0 * cfg.input_range  # |a cos + b cos| <= |a| + |b|
    if cfg.has_reference:
        e_max += 2.0 * abs(cfg.ref_amp)
    chi = list(cfg.chi)
    if len(chi) > 1:
        s_max = [abs(r[2]) * (1 + abs(cfg.res_drift[k][2]) if k < len(cfg.res_drift) else 1)
                 for k, r in enumerate(cfg.resonances)]
        worst = (1.0 + abs(cfg.chi2_drift)) * (1.0 + sum(s_max))
        chi[1] = chi[1] * worst
    p_max = sum(abs(c) * e_max ** (k + 1) for k, c in enumerate(chi))
    return p_max + 4.0 * cfg.noise_std


def measure(
    a: float,
    b: float,
    cfg: Exp001Config,
    rng: np.random.Generator,
    *,
    chi: tuple[float, ...] | None = None,
    ideal: bool = False,
    drifted: bool = True,
) -> np.ndarray:
    """Physical part of the pipeline: encode -> medium -> detector (-> ADC).

    ``ideal`` skips noise and digitisation (used for calibration). ``drifted=False`` measures
    the medium as it was at calibration time, ignoring ``chi2_drift`` and ``res_drift``.
    """
    t = _time(cfg)
    modes = cfg.encoding.encode(a, b)
    e = superpose(modes, t)
    chi = cfg.chi if chi is None else chi
    drifting = drifted and (cfg.chi2_drift or cfg.resonance_drifts)
    if len(chi) > 1 and chi[1] and (cfg.resonant or drifting):
        # Dispersive chi2: each mixing product sees chi2 at its own output frequency.
        p = polarisation(e, (chi[0], 0.0, *chi[2:]))
        p = p + chi[1] * quadratic_response(modes, t, lambda f: cfg.chi2_gain(f, drifted))
    else:
        p = polarisation(e, chi)
    if ideal:
        return p
    p = add_noise(p, cfg.noise_std, rng)
    if cfg.adc_bits is not None:
        p = quantise(p, cfg.adc_bits, adc_full_scale(cfg))
    return p


def make_decoder(
    cfg: Exp001Config, rng: np.random.Generator
) -> LockInDecoder | RatiometricDecoder:
    """Build the decoder.

    Without a reference: a lock-in calibrated once with a known pair ``(r, r)``.
    With a reference: a ratiometric decoder that divides by the simultaneous reference product.
    """
    enc = cfg.encoding
    if cfg.has_reference:
        rdec = RatiometricDecoder(
            data=LockInDecoder(enc.sum_frequency, cfg.dt, cfg.n_samples),
            ref=LockInDecoder(enc.ref_sum_frequency, cfg.dt, cfg.n_samples),
            ref_product=cfg.ref_amp**2,
        )
        if cfg.resonant:
            # chi2 differs at the data and reference frequencies even before drift: calibrate
            # that fixed ratio once with a known pair, then let the reference track drift.
            r = cfg.input_range
            got = rdec.decode(measure(r, r, cfg, rng, ideal=True, drifted=False))
            rdec.ref_product = rdec.ref_product * (r * r / got) if got else 0.0
        return rdec
    dec = LockInDecoder(enc.sum_frequency, cfg.dt, cfg.n_samples)
    r = cfg.input_range
    cal_chi = cfg.calibration_chi if cfg.calibration_chi is not None else cfg.chi
    try:
        dec.calibrate(
            measure(r, r, cfg, rng, chi=cal_chi, ideal=True, drifted=False), expected=r * r
        )
    except ValueError:
        dec.scale = 0.0  # nothing at f1+f2: a linear medium has no product to calibrate on
    return dec


def run(cfg: Exp001Config) -> Exp001Result:
    """Run ``cfg.n_trials`` random multiplications and compare with digital ``a * b``."""
    rng = np.random.default_rng(cfg.seed)
    dec = make_decoder(cfg, rng)
    r = cfg.input_range
    a = rng.uniform(-r, r, cfg.n_trials)
    b = rng.uniform(-r, r, cfg.n_trials)
    decoded = np.array([dec.decode(measure(ai, bi, cfg, rng)) for ai, bi in zip(a, b, strict=True)])
    stats = error_stats(decoded, a * b, full_range=2.0 * r * r)

    t = _time(cfg)
    power = float(np.mean([np.mean(superpose(cfg.encoding.encode(ai, bi), t) ** 2)
                           for ai, bi in zip(a, b, strict=True)]))
    gain = _effective_gain(dec, cfg, rng)
    predicted = abs(gain) * cfg.noise_std * math.sqrt(2.0 / cfg.n_samples)
    return Exp001Result(
        config=cfg,
        stats=stats,
        predicted_noise_rmse=predicted,
        mean_input_power=power,
        latency=cfg.duration,
        decoder_macs=dec.multiply_accumulates,
        calibration_scale=gain,
    )


def _effective_gain(
    dec: LockInDecoder | RatiometricDecoder, cfg: Exp001Config, rng: np.random.Generator
) -> float:
    """Factor from raw lock-in units to output units (for the noise prediction)."""
    if isinstance(dec, LockInDecoder):
        return dec.scale
    r = dec.ref.raw(measure(0.0, 0.0, cfg, rng, ideal=True, drifted=False))
    return 0.0 if r == 0 else dec.ref_product / r


# --- sweeps -------------------------------------------------------------------------------

REFERENCE = {"ref_f1": 47.0, "ref_f2": 59.0, "ref_amp": 1.0}  # collision-free with 30/42 Hz
NEAR_REFERENCE = {"ref_f1": 5.0, "ref_f2": 68.0, "ref_amp": 1.0}  # readout 73 Hz, 1 Hz from data
# Resonant medium used by the sweeps: background chi2 plus a peak 4x stronger at 200 Hz,
# 20 Hz half-width. Data carriers 30/42 Hz read out at 72 Hz, far below the peak.
RESONANCE = {"resonances": ((200.0, 20.0, 4.0),)}
RES_SHIFTS = [0.0, 1.0, 2.0, 5.0, 10.0, 20.0]  # Hz, i.e. 0 to 1 linewidth
RES_FRACTIONS = [0.0, 0.02, 0.05, 0.1, 0.2]  # width / strength drift
# A richer medium: three resonances. Data readout at 72 Hz sits on the tail of the 120 Hz one.
MULTI_RESONANCE = {"resonances": ((120.0, 15.0, 3.0), (200.0, 20.0, 4.0), (290.0, 25.0, 2.0))}


def shift_drift(hz: float, n: int = 1) -> tuple[tuple[float, float, float], ...]:
    return ((hz, 0.0, 0.0),) * n
# Collision-free reference pairs for 30/42 Hz whose readout runs from 1 Hz off the data readout
# up to the resonance peak.
REFERENCE_POSITIONS = [(5.0, 68.0), (47.0, 59.0), (5.0, 131.0), (5.0, 155.0), (20.0, 160.0), (40.0, 160.0)]


def predicted_error(cfg: Exp001Config) -> float:
    """Predicted relative gain error of the decoded product after drift.

    Ratio of the in-phase chi2 change at the data readout to that at the reference readout,
    minus 1 (without a reference: the change at the data readout alone, minus 1).
    """
    def change(f: float) -> float:
        # The lock-in reads the in-phase (real) part of the response.
        return cfg.chi2_gain(f, True).real / cfg.chi2_gain(f, False).real

    c_data = change(cfg.encoding.sum_frequency)
    if not cfg.has_reference:
        return c_data - 1.0
    return c_data / change(cfg.encoding.ref_sum_frequency) - 1.0


def sweep(base: Exp001Config, name: str, values: list[Any], **fixed: Any) -> list[Exp001Result]:
    return [run(replace(base, **fixed, **{name: v})) for v in values]


def run_all(base: Exp001Config) -> dict[str, list[Exp001Result]]:
    """The full Experiment 001 programme: baseline, controls and sweeps."""
    nominal = base.chi
    drift = [-0.2, -0.05, 0.0, 0.05, 0.2]
    return {
        "baseline": [run(base)],
        "null_control_linear_medium": [run(replace(base, chi=(1.0, 0.0, 0.0)))],
        "noise": sweep(base, "noise_std", [0.0, 1e-3, 1e-2, 3e-2, 0.1, 0.3]),
        "adc_bits": sweep(base, "adc_bits", [4, 6, 8, 10, 12, 16], noise_std=1e-3),
        "latency": sweep(base, "duration", [0.25, 0.5, 1.0, 2.0, 4.0], noise_std=0.1),
        "chi2_drift": [
            run(replace(base, chi=(nominal[0], nominal[1] * (1 + d), *nominal[2:]),
                        calibration_chi=nominal))
            for d in drift
        ],
        "chi2_drift_with_reference": [
            run(replace(base, chi=(nominal[0], nominal[1] * (1 + d), *nominal[2:]),
                        calibration_chi=nominal, **REFERENCE))
            for d in drift
        ],
        "resonance_shift_no_reference": sweep(
            base, "res_drift", [shift_drift(s) for s in RES_SHIFTS], **RESONANCE
        ),
        "resonance_shift_with_reference": sweep(
            base, "res_drift", [shift_drift(s) for s in RES_SHIFTS], **RESONANCE, **REFERENCE
        ),
        "reference_position_near_resonance": [
            run(replace(base, res_drift=shift_drift(5.0), ref_f1=r1, ref_f2=r2, **RESONANCE))
            for r1, r2 in REFERENCE_POSITIONS
        ],
        "linewidth_drift_multi_resonance": sweep(
            base, "res_drift", [((0.0, x, 0.0),) * 3 for x in RES_FRACTIONS], **MULTI_RESONANCE
        ),
        "linewidth_drift_multi_resonance_reference": sweep(
            base, "res_drift", [((0.0, x, 0.0),) * 3 for x in RES_FRACTIONS],
            **MULTI_RESONANCE, **NEAR_REFERENCE,
        ),
        "strength_drift_multi_resonance": sweep(
            base, "res_drift", [((0.0, 0.0, x),) * 3 for x in RES_FRACTIONS], **MULTI_RESONANCE
        ),
        "strength_drift_multi_resonance_reference": sweep(
            base, "res_drift", [((0.0, 0.0, x),) * 3 for x in RES_FRACTIONS],
            **MULTI_RESONANCE, **NEAR_REFERENCE,
        ),
        "chi3_contamination": sweep(
            base, "chi", [(0.0, 1.0, c) for c in (0.0, 0.1, 0.5, 1.0)]
        ),
        "carrier_collision_control": sweep(
            base, "chi", [(0.0, 1.0, c) for c in (0.0, 0.1, 0.5)], f1=30.0, f2=60.0
        ),
    }


# --- reporting ----------------------------------------------------------------------------

_SWEEP_PARAM = {
    "noise": ("noise_std", lambda r: f"{r.config.noise_std:g}"),
    "adc_bits": ("adc_bits", lambda r: str(r.config.adc_bits)),
    "latency": ("duration", lambda r: f"{r.config.duration:g}"),
    "chi2_drift": (
        "chi2 / chi2_cal",
        lambda r: f"{r.config.chi[1] / r.config.calibration_chi[1]:.2f}",
    ),
    "chi2_drift_with_reference": (
        "chi2 / chi2_cal (reference at 47+59 Hz)",
        lambda r: f"{r.config.chi[1] / r.config.calibration_chi[1]:.2f}",
    ),
    "resonance_shift_no_reference": (
        "resonance shift, Hz (peak 200 Hz, half-width 20 Hz; data at 72 Hz)",
        lambda r: f"{r.config.res_drift[0][0]:g}",
    ),
    "resonance_shift_with_reference": (
        "resonance shift, Hz (reference at 47+59 = 106 Hz)",
        lambda r: f"{r.config.res_drift[0][0]:g}",
    ),
    "linewidth_drift_multi_resonance": (
        "linewidth drift, all of 120/200/290 Hz resonances (no reference)",
        lambda r: f"{r.config.res_drift[0][1]:+.0%}",
    ),
    "linewidth_drift_multi_resonance_reference": (
        "linewidth drift, all resonances (reference at 73 Hz)",
        lambda r: f"{r.config.res_drift[0][1]:+.0%}",
    ),
    "strength_drift_multi_resonance": (
        "strength drift, all resonances (no reference)",
        lambda r: f"{r.config.res_drift[0][2]:+.0%}",
    ),
    "strength_drift_multi_resonance_reference": (
        "strength drift, all resonances (reference at 73 Hz)",
        lambda r: f"{r.config.res_drift[0][2]:+.0%}",
    ),
    "reference_position_near_resonance": (
        "reference readout, Hz (resonance shift 5 Hz)",
        lambda r: f"{r.config.encoding.ref_sum_frequency:g}",
    ),
    "chi3_contamination": ("chi3", lambda r: f"{r.config.chi[2]:g}"),
    "carrier_collision_control": (
        "chi3 (f1=30, f2=60)",
        lambda r: f"{r.config.chi[2]:g}",
    ),
    "baseline": ("config", lambda r: "chi2=1, no noise"),
    "null_control_linear_medium": ("config", lambda r: "chi2=0 (linear medium)"),
}


def format_report(results: dict[str, list[Exp001Result]], linear_ok: bool) -> str:
    lines = ["# storagexx Experiment 001 - results", ""]
    lines.append(f"Decoder is a linear functional: **{'yes' if linear_ok else 'NO'}**")
    lines.append("")
    for name, rs in results.items():
        label, fmt = _SWEEP_PARAM[name]
        lines += [f"## {name}", "",
                  f"| {label} | RMSE | max abs err | bias | eff. bits | predicted noise RMSE |",
                  "|---|---|---|---|---|---|"]
        for r in rs:
            s = r.stats
            lines.append(
                f"| {fmt(r)} | {s.rmse:.3g} | {s.max_abs:.3g} | {s.bias:+.2g} | "
                f"{s.effective_bits:.1f} | {r.predicted_noise_rmse:.3g} |"
            )
        lines.append("")
    b = results["baseline"][0]
    lines += [
        "## Cost accounting (baseline)", "",
        f"- Physical latency (readout window): {b.latency:g} time units",
        f"- Mean input field power: {b.mean_input_power:.3g} (arbitrary units)",
        f"- Decoder: {b.decoder_macs} multiply-accumulates per result "
        "(a digital multiply is 1)",
        f"- Calibration: one known pair, scale = {b.calibration_scale:.4g}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=Path("runs"))
    args = parser.parse_args(argv)

    base = Exp001Config(n_trials=args.trials, seed=args.seed)
    results = run_all(base)
    dec = make_decoder(base, np.random.default_rng(args.seed))
    linear_ok = is_linear(dec.decode, base.n_samples, np.random.default_rng(args.seed))
    report = format_report(results, linear_ok)
    print(report)

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = args.out / f"exp001-{stamp}.json"
    payload = {
        "experiment": "001-emergent-multiplication",
        "timestamp": stamp,
        "seed": args.seed,
        "decoder_linear": linear_ok,
        "results": {k: [r.to_dict() for r in v] for k, v in results.items()},
    }
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
