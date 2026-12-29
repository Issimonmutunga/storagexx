"""How much drift does a reference channel still cancel in a resonant chi2 medium?

The medium has a background chi2 plus a Lorentzian resonance (default: 4x stronger peak at
200 Hz, 20 Hz half-width). Between calibration and use, chi2 drifts by +/-5% overall and the
resonance moves by +/- the shift. For each shift, runs the discovery search and records the best
drift-robust precision with and without a reference channel, and where the best setup places
its readouts relative to the peak. Every run is stored in the database, and a summary is
written to site/data/resonance.json for the public site.

Usage: python scripts/resonance_study.py [--generations 150] [--shifts 0 1 2 5 10 20]
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from storagexx.discovery import Environment, EvolutionarySearch, Store, Weights

ROOT = Path(__file__).resolve().parents[1]


def summarise(evals: list[dict]) -> dict:
    ok = [e for e in evals if e["null_control_ok"]]
    ref = [e for e in ok if e["use_reference"]]
    plain = [e for e in ok if not e["use_reference"]]
    best_ref = max(ref, key=lambda e: e["drift_bits"], default=None)
    best_plain = max(plain, key=lambda e: e["drift_bits"], default=None)
    out = {
        "evaluations": len(evals),
        "plain_drift_bits": best_plain["drift_bits"] if best_plain else None,
        "ref_drift_bits": best_ref["drift_bits"] if best_ref else None,
        "ref_share_top50": None,
        "best_ref": None,
    }
    top = sorted(ok, key=lambda e: e["fitness"], reverse=True)[:50]
    if top:
        out["ref_share_top50"] = sum(bool(e["use_reference"]) for e in top) / len(top)
    if best_ref:
        out["best_ref"] = {
            k: best_ref[k]
            for k in ("f1", "f2", "fr1", "fr2", "duration", "adc_bits", "effective_bits",
                      "drift_bits", "decoder_macs")
        }
        out["best_ref"]["data_hz"] = best_ref["f1"] + best_ref["f2"]
        out["best_ref"]["ref_hz"] = best_ref["fr1"] + best_ref["fr2"]
        out["best_ref"]["spacing_hz"] = abs(out["best_ref"]["ref_hz"] - out["best_ref"]["data_hz"])
    if best_plain:
        out["best_plain"] = {
            k: best_plain[k] for k in ("f1", "f2", "duration", "adc_bits", "effective_bits",
                                       "drift_bits")
        }
        out["best_plain"]["data_hz"] = best_plain["f1"] + best_plain["f2"]
    # Does the search use the resonance's extra gain? Readout frequency of the top setups.
    out["top_data_hz"] = [e["f1"] + e["f2"] for e in top[:10]]
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--generations", type=int, default=150)
    p.add_argument("--shifts", type=float, nargs="+", default=[0.0, 1.0, 2.0, 5.0, 10.0, 20.0])
    p.add_argument("--strength", type=float, default=4.0)
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--out", default=str(ROOT / "site" / "data" / "resonance.json"))
    args = p.parse_args()

    store = Store(args.db)
    weights = Weights()
    levels = []
    for level in args.shifts:
        env = Environment(res_strength=args.strength, res_shift=level)
        rid = store.new_run(env, weights, f"resonance study: shift={level:g} Hz")
        search = EvolutionarySearch(env, weights, seed=0)
        t0 = time.monotonic()
        for _ in range(args.generations):
            store.record(rid, search.step())
        row = {"shift": level, "run_id": rid, **summarise(store.evaluations(rid))}
        levels.append(row)
        print(f"shift {level:g} Hz: plain {row['plain_drift_bits']:.2f} bits, "
              f"reference {row['ref_drift_bits']:.2f} bits, "
              f"best ref readouts {row['best_ref']['data_hz'] if row['best_ref'] else '-'}/"
              f"{row['best_ref']['ref_hz'] if row['best_ref'] else '-'} Hz, "
              f"top data readouts {row['top_data_hz'][:5]}, "
              f"ref share {row['ref_share_top50']:.0%}  ({time.monotonic() - t0:.0f}s)",
              flush=True)

    env = Environment(res_strength=args.strength)
    payload = {
        "generations": args.generations,
        "drift": env.drift,
        "res_freq": env.res_freq,
        "res_linewidth": env.res_linewidth,
        "res_strength": env.res_strength,
        "model": "chi2(f) = chi2 (1 + drift) (1 + strength / (1 - i (f - f_res - shift) / width)); "
                 "drift and shift signs unknown (worst case)",
        "levels": levels,
    }
    Path(args.out).write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
