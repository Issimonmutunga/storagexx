"""Export a compact reference dataset from a discovery run for the static site.

Usage: python scripts/build_reference.py [--db runs/discovery.sqlite] [--run-id N]
                                         [--out site/data/reference.json]

The file is a faithful subset of the run: every generation, the full Pareto front, the top
configurations, the feasibility report computed on *all* evaluations, and an evenly spaced
sample of evaluations for the scatter chart.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from storagexx.discovery import Store, assess, pareto_front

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
    payload = {
        "kind": "storagexx-reference-run",
        "exported": datetime.now(UTC).isoformat(timespec="seconds"),
        "run": run,
        "summary": {"evaluations": len(evals), "generations": len(gens)},
        "feasibility": assess(evals, gens),
        "generations": gens,
        "pareto": pareto_front(evals),
        "top": sorted(evals, key=lambda e: e["fitness"], reverse=True)[:25],
        "sample": evals[::step],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"run {rid}: {len(evals)} evaluations, {len(gens)} generations -> {out} "
          f"({out.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
