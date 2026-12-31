"""Re-score the resonance study's headline setups on the held-out panel.

Usage: python scripts/validate_resonance.py [--db runs/discovery.sqlite]
                                            [--data site/data/resonance.json]

For every level and component in the study file, the most drift-robust setup with a reference
and without one (the ones behind ``ref_drift_bits`` / ``plain_drift_bits``) are re-scored on
noise seeds the search never used, in the same environment (read from the run). Adds
``ref_held_out`` / ``plain_held_out`` to each entry.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from storagexx.discovery import Candidate, Environment, Store, Weights
from storagexx.discovery.validate import held_out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--data", default="site/data/resonance.json")
    args = p.parse_args()
    store, path = Store(args.db), Path(args.data)
    data = json.loads(path.read_text(encoding="utf-8"))
    for entry in [*data["levels"], *data["components"]]:
        run = store.get_run(entry["run_id"])
        env, weights = Environment.from_dict(run["environment"]), Weights(**run["weights"])
        evals = store.evaluations(entry["run_id"])
        label = entry.get("component") or f"severity {entry['severity']}"
        for key, use_ref in (("ref", 1), ("plain", 0)):
            pool = [e for e in evals if int(e["use_reference"]) == use_ref and e["null_control_ok"]]
            if not pool:
                continue
            best = max(pool, key=lambda e: e["drift_bits"])
            h = held_out(Candidate.from_dict(best), env, weights)
            entry[f"{key}_held_out"] = h.drift_bits
            stored = entry[f"{key}_drift_bits"]
            print(f"{label:>14} {key:>5}: search {best['drift_bits']:.2f} (file {stored:.2f})"
                  f" -> held out {h.drift_bits:.2f} +/- {h.drift_bits_sd:.2f}")
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
