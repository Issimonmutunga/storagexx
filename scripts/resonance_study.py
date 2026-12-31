"""How much drift does a reference channel still cancel in a medium with several resonances?

The medium has a background chi2 plus three Lorentzian resonances (120, 200 and 290 Hz). After
calibration, chi2 drifts +/-5% overall and every resonance may move, widen or narrow, and
strengthen or weaken. Drift severity k scales all three: k = 1 means 5 Hz, 10% width and 10%
strength. Candidates are scored on the worst of several corner scenarios. The study runs the
discovery search at each severity, then at k = 1 with only one kind of drift at a time, and
records the best drift-robust precision with and without a reference channel and where the
best setups read out. Runs are stored in the database; a summary goes to
site/data/resonance.json for the public site.

Usage: python scripts/resonance_study.py [--generations 120] [--levels 0 0.25 0.5 1 2]
       python scripts/resonance_study.py --only position --generations 300 --seeds 1 2 3
         (reruns one component with several search seeds and updates its entry in the JSON)
       add --warm-start to begin each rerun from the most drift-robust setups of the
         severity runs (all kinds of drift at once) recorded in the JSON
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from storagexx.discovery import Environment, EvolutionarySearch, Store, Weights, robust_seeds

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


MEDIUM = ((120.0, 15.0, 3.0), (200.0, 20.0, 4.0), (290.0, 25.0, 2.0))
UNIT = {"res_shift": 5.0, "res_width_drift": 0.1, "res_strength_drift": 0.1}
COMPONENTS = {"position": "res_shift", "width": "res_width_drift", "strength": "res_strength_drift"}


def study_run(store: Store, weights: Weights, env: Environment, note: str, generations: int,
              extra: dict, seed: int = 0, warm: list | None = None) -> dict:
    rid = store.new_run(env, weights, note)
    search = EvolutionarySearch(env, weights, seed=seed)
    if warm:
        search.seed_candidates(warm)
    t0 = time.monotonic()
    for _ in range(generations):
        store.record(rid, search.step())
    row = {**extra, "run_id": rid, **summarise(store.evaluations(rid))}
    br = row["best_ref"]
    print(f"{note}: plain {row['plain_drift_bits']:.2f} bits, reference "
          f"{row['ref_drift_bits']:.2f} bits, best readouts "
          f"{br['data_hz'] if br else '-'}/{br['ref_hz'] if br else '-'} Hz, "
          f"top data readouts {row['top_data_hz'][:5]}  ({time.monotonic() - t0:.0f}s)", flush=True)
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--generations", type=int, default=120)
    p.add_argument("--levels", type=float, nargs="+", default=[0.0, 0.25, 0.5, 1.0, 2.0])
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--out", default=str(ROOT / "site" / "data" / "resonance.json"))
    p.add_argument("--only", choices=list(COMPONENTS), help="rerun just this component")
    p.add_argument("--seeds", type=int, nargs="+", default=[0], help="search seeds (with --only)")
    p.add_argument("--warm-start", action="store_true",
                   help="with --only: start from the most robust setups of the severity runs")
    args = p.parse_args()

    store = Store(args.db)
    weights = Weights()
    if args.only:
        rerun_component(store, weights, args)
        return
    levels = []
    for k in args.levels:
        env = Environment(resonances=MEDIUM, **{key: k * v for key, v in UNIT.items()})
        levels.append(study_run(store, weights, env, f"multi-resonance study: severity {k:g}",
                                args.generations, {"severity": k}))
    components = []
    for name, key in COMPONENTS.items():
        env = Environment(resonances=MEDIUM, **{key: UNIT[key]})
        components.append(study_run(store, weights, env, f"multi-resonance study: {name} only",
                                    args.generations, {"component": name, key: UNIT[key]}))

    env = Environment(resonances=MEDIUM, **UNIT)
    payload = {
        "generations": args.generations,
        "drift": env.drift,
        "resonances": [list(r) for r in MEDIUM],
        "unit": UNIT,
        "drift_scenarios": env.drift_scenarios,
        "model": "chi2(f) = chi2 (1 + drift) (1 + sum_k R_k / (1 - i (f - f_k) / w_k)); "
                 "severity k moves f_k by k*5 Hz and scales w_k, R_k by 1 +/- k*10%; worst of "
                 "corner scenarios",
        "levels": levels,
        "components": components,
    }
    Path(args.out).write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"wrote {args.out}")


def rerun_component(store: Store, weights: Weights, args: argparse.Namespace) -> None:
    """Rerun one drift component with several seeds; keep the best and record every seed."""
    key = COMPONENTS[args.only]
    env = Environment(resonances=MEDIUM, **{key: UNIT[key]})
    out = Path(args.out)
    payload = json.loads(out.read_text(encoding="utf-8"))
    warm = None
    if args.warm_start:
        rows = [e for lv in payload["levels"] if lv["severity"] > 0
                for e in store.evaluations(lv["run_id"])]
        warm = robust_seeds(rows, 8)
        print(f"warm start from {len(warm)} setups of the severity runs", flush=True)
    tag = ", warm start" if warm else ""
    runs = [
        study_run(store, weights, env, f"multi-resonance study: {args.only} only, seed {seed}{tag}",
                  args.generations,
                  {"component": args.only, key: UNIT[key], "seed": seed, "warm_start": bool(warm)},
                  seed, warm)
        for seed in args.seeds
    ]
    best = max(runs, key=lambda r: r["ref_drift_bits"] or -1.0)
    best = {**best, "generations": args.generations,
            "seeds": [{k: r[k] for k in ("seed", "run_id", "plain_drift_bits", "ref_drift_bits",
                                         "ref_share_top50", "warm_start")}
                      | {"data_hz": r["best_ref"]["data_hz"] if r["best_ref"] else None,
                         "ref_hz": r["best_ref"]["ref_hz"] if r["best_ref"] else None}
                      for r in runs]}
    payload["components"] = [best if c["component"] == args.only else c
                             for c in payload["components"]]
    out.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    print(f"updated {args.only} in {out}")


if __name__ == "__main__":
    main()
