"""Export a compact reference dataset from a discovery run for the static site.

Usage: python scripts/build_reference.py [--db runs/discovery.sqlite] [--run-id N]
                                         [--out site/data/reference.json]

The file is a faithful subset of the run: every generation, the full Pareto front, the top
configurations, the feasibility report computed on *all* evaluations, and an evenly spaced
sample of evaluations for the scatter chart. The top configurations, and the best on precision
and on drift, are re-scored on a held-out panel of unseen noise seeds (``held_out`` fields);
the scorecard grades on those, since the search's own scores favour lucky winners.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from storagexx.discovery import Candidate, Environment, Store, Weights, assess, pareto_front
from storagexx.discovery.validate import held_out

SAMPLE = 1500


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--run-id", type=int)
    p.add_argument("--out", default="site/data/reference.json")
    args = p.parse_args()

    store = Store(args.db)
    run = store.get_run(args.run_id) if args.run_id else store.latest_run()
    if run is None:
        raise SystemExit("no run found")
    rid = run["id"]
    evals = store.evaluations(rid, order="id")
    gens = store.generations(rid)
    step = max(1, len(evals) // SAMPLE)
    env, weights = Environment.from_dict(run["environment"]), Weights(**run["weights"])
    top = sorted(evals, key=lambda e: e["fitness"], reverse=True)[:25]
    for e in top:
        e["held_out"] = held_out(Candidate.from_dict(e), env, weights).to_dict()
    picks = {
        "precision": max(evals, key=lambda e: e["effective_bits"]),
        "drift": max(evals, key=lambda e: e["drift_bits"]),
        "plain": max((e for e in evals if not e["use_reference"]), key=lambda e: e["drift_bits"],
                     default=None),
    }
    validated = {k: {**held_out(Candidate.from_dict(e), env, weights).to_dict(), "id": e["id"]}
                 for k, e in picks.items() if e is not None}
    for k, v in validated.items():
        print(f"held out {k}: search {picks[k]['effective_bits' if k == 'precision' else 'drift_bits']:.2f}"
              f" -> {v['effective_bits' if k == 'precision' else 'drift_bits']:.2f} bits")
    payload = {
        "kind": "storagexx-reference-run",
        "exported": datetime.now(UTC).isoformat(timespec="seconds"),
        "run": run,
        "summary": {"evaluations": len(evals), "generations": len(gens)},
        "feasibility": assess(evals, gens, validated),
        "generations": gens,
        "pareto": pareto_front(evals),
        "top": top,
        "sample": evals[::step],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"run {rid}: {len(evals)} evaluations, {len(gens)} generations -> {out} "
          f"({out.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
