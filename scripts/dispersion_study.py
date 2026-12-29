"""How much drift does a reference channel still cancel when chi2 drift is dispersive?

For each dispersion level, runs the discovery search (default environment otherwise) and
records the best drift-robust precision with and without a reference channel, and how far the
best reference readout sits from the data readout. Every run is stored in the database, and a
summary is written to site/data/dispersion.json for the public site.

Usage: python scripts/dispersion_study.py [--generations 150] [--levels 0 0.5 1 2 4]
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
        out["best_ref"]["spacing_hz"] = abs(
            best_ref["fr1"] + best_ref["fr2"] - best_ref["f1"] - best_ref["f2"]
        )
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--generations", type=int, default=150)
    p.add_argument("--levels", type=float, nargs="+", default=[0.0, 0.5, 1.0, 2.0, 4.0])
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--out", default=str(ROOT / "site" / "data" / "dispersion.json"))
    args = p.parse_args()

    store = Store(args.db)
    weights = Weights()
    levels = []
    for level in args.levels:
        env = Environment(dispersion=level)
        rid = store.new_run(env, weights, f"dispersion study: dispersion={level:g}")
        search = EvolutionarySearch(env, weights, seed=0)
        t0 = time.monotonic()
        for _ in range(args.generations):
            store.record(rid, search.step())
        row = {"dispersion": level, "run_id": rid, **summarise(store.evaluations(rid))}
        levels.append(row)
        print(f"dispersion {level:g}: plain {row['plain_drift_bits']:.2f} bits, "
              f"reference {row['ref_drift_bits']:.2f} bits, "
              f"spacing {row['best_ref']['spacing_hz'] if row['best_ref'] else '-'} Hz, "
              f"ref share {row['ref_share_top50']:.0%}  ({time.monotonic() - t0:.0f}s)",
              flush=True)

    env = Environment()
    payload = {
        "generations": args.generations,
        "drift": env.drift,
        "dispersion_f0": env.dispersion_f0,
        "model": "drift(f) = drift * (1 +/- dispersion * (f - f0) / f0), tilt sign unknown "
                 "(worst case of both)",
        "levels": levels,
    }
    Path(args.out).write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
