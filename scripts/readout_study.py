"""Study 002: can readout get cheap enough? (preregistered: docs/prereg-002-readout.md)

Usage: python scripts/readout_study.py [--out site/data/readout.json]

Graded part: K products in one medium (K = 1 .. the largest collision-free K), digital and
analog readout, worst-product bits through +/-5 % drift on the held-out panel, and cost per
product. Exploratory part (no pass marks): carrier phase noise, carrier frequency error and
weaker nonlinearity, on the single-product allocation.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from storagexx.experiments.exp002_parallel_readout import (
    ANALOG_COST,
    Config,
    allocate,
    digital_cost,
    held_out_bits,
    max_k,
)

COST_PASS, BITS_PASS, ANALOG_GRADED = 10.0, 6.0, 0.0025
ANALOG_LEVELS = (0.001, 0.0025, 0.01)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", default="site/data/readout.json")
    args = p.parse_args()
    rng = np.random.default_rng(2002)

    kmax, _ = max_k(rng)
    kmax2, _ = max_k(np.random.default_rng(2002), chi3=False, limit=60, restarts=3, tries=600)
    print(f"largest collision-free K: {kmax} (with chi3), {kmax2} (chi2 only, exploratory)")

    rows = []
    for k in range(1, kmax + 1):
        carriers = allocate(k, np.random.default_rng(2002 + k))
        if carriers is None:
            print(f"K={k}: no allocation on this seed, skipped")
            continue
        cfg = Config(tuple(carriers))
        d_bits, d_sd = held_out_bits(cfg)
        row = {"k": k, "carriers": carriers, "amplitude": cfg.amplitude,
               "digital": {"bits": d_bits, "sd": d_sd, "cost": digital_cost(k, cfg.n_samples)},
               "analog": {}}
        for err in ANALOG_LEVELS:
            a_bits, a_sd = held_out_bits(replace(cfg, readout="analog", analog_error=err))
            row["analog"][str(err)] = {"bits": a_bits, "sd": a_sd, "cost": ANALOG_COST}
        rows.append(row)
        print(f"K={k}: digital {d_bits:.2f} bits at {row['digital']['cost']:.0f} MACs/product; analog "
              + ", ".join(f"{float(e) * 100:g}%: {v['bits']:.2f}" for e, v in row["analog"].items()))

    def passes(mode: str, r: dict) -> bool:
        v = r["digital"] if mode == "digital" else r["analog"][str(ANALOG_GRADED)]
        return v["cost"] <= COST_PASS and v["bits"] >= BITS_PASS

    digital_pass = [r["k"] for r in rows if passes("digital", r)]
    analog_pass = [r["k"] for r in rows if passes("analog", r)]
    n = Config((1, 2)).n_samples
    floor = 4 * np.log2(n)  # FFT cost per product even at K = N/2, the most bins there are
    verdict = {
        "digital_passes": bool(digital_pass),
        "analog_passes": bool(analog_pass),
        "analog_pass_k": analog_pass,
        "digital_floor_macs": float(floor),
        "text": (
            ("Digital readout passes." if digital_pass else
             f"Digital readout fails: the cheapest it can be is about {floor:.0f} MACs per product even "
             f"with all {n // 2} bins in use, and collisions cap K at {kmax}.")
            + (f" Analog readout passes at {ANALOG_GRADED * 100:g}% analog error for K = "
               f"{', '.join(map(str, analog_pass))}." if analog_pass else
               f" Analog readout fails at {ANALOG_GRADED * 100:g}% analog error.")
        ),
    }
    print(verdict["text"])

    # ---- exploratory: realism on the single-product allocation -------------------------------
    base = Config(tuple(rows[0]["carriers"]))
    print("exploratory, single product, digital readout:")

    def sweep(name: str, values, make):
        out = []
        for v in values:
            b, sd = held_out_bits(make(v))
            out.append({"value": v, "bits": b, "sd": sd})
            print(f"  {name} {v:g}: {b:.2f} bits")
        return out

    explore = {
        "phase_noise": sweep("phase noise (rad/sqrt s)", (0.0, 0.001, 0.01, 0.1, 1.0),
                             lambda v: replace(base, phase_noise=v)),
        "freq_error": sweep("frequency error (fraction)", (0.0, 1e-6, 1e-5, 1e-4, 1e-3),
                            lambda v: replace(base, freq_error=v)),
        "nonlinearity": sweep("chi2 (chi3 scaled alike)", (0.2, 0.02, 0.002, 0.0002, 0.00002),
                              lambda v: replace(base, chi=(1.0, v, v / 4))),
    }
    # While noise-limited, bits rise by 1/2 per doubling of the window: time needed for 8 bits.
    for e in explore["nonlinearity"]:
        e["window_for_8_bits_s"] = float(base.duration * 4 ** max(0.0, 8.0 - e["bits"]))

    payload = {
        "kind": "storagexx-readout-study",
        "preregistration": "docs/prereg-002-readout.md",
        "exported": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": {"chi": list(base.chi), "noise_std": base.noise_std, "adc_bits": base.adc_bits,
                  "field_budget": base.field_budget, "window_s": base.duration,
                  "n_samples": base.n_samples, "drift": 0.05, "panel": "seeds 101-103 x 200 trials"},
        "pass_marks": {"macs_per_product": COST_PASS, "bits": BITS_PASS, "analog_error": ANALOG_GRADED},
        "k_max": kmax, "k_max_chi2_only": kmax2,
        "rows": rows, "verdict": verdict, "exploratory": explore,
    }
    out = Path(args.out)
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
