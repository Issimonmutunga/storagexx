"""Run the discovery search headless and record it, without the web server.

Usage: python scripts/run_discovery.py [--generations 400] [--db runs/discovery.sqlite]
                                       [--note "..."]

Starts a new run with the default environment and weights, so it can be exported with
scripts/build_reference.py afterwards.
"""

from __future__ import annotations

import argparse
import time

from storagexx.discovery import Environment, EvolutionarySearch, Store, Weights, assess


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--generations", type=int, default=400)
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--note", default="")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()

    store = Store(args.db)
    env, weights = Environment(), Weights()
    rid = store.new_run(env, weights, args.note)
    search = EvolutionarySearch(env, weights, seed=args.seed)
    t0 = time.monotonic()
    for _ in range(args.generations):
        rec = search.step()
        store.record(rid, rec)
        if rec.generation % 25 == 0:
            b = rec.best
            print(f"gen {rec.generation:4d}  fitness {b.fitness:6.2f}  bits {b.effective_bits:5.2f}  "
                  f"drift {b.drift_bits:5.2f}  ref={b.candidate.use_reference}  "
                  f"{time.monotonic() - t0:6.0f}s", flush=True)
    report = assess(store.evaluations(rid), store.generations(rid))
    print(f"run {rid}: {report['verdict']}")
    for c in report["criteria"]:
        print(f"  {c['status']:8s} {c['name']}: {c['value']}")


if __name__ == "__main__":
    main()
