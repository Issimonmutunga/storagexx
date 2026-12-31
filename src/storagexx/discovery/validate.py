"""Held-out validation: re-score setups on noise the search never saw.

Every candidate in a search is scored with the same noise seed and a modest number of trials.
Picking the best of thousands of candidates on one fixed test favours those that happened to
suit it (the winner's curse), so the scores of the winners are biased upwards. Reported
numbers should therefore come from a *held-out panel*: fresh seeds and more trials, used only
after the search has chosen.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from storagexx.discovery.evaluate import Environment, Evaluation, Weights, evaluate
from storagexx.discovery.space import Candidate

# Seeds the search never uses (it uses Environment.seed, 0 by default). One panel everywhere
# (reference export, shared-run server, devices), so every reported score is comparable. Three
# seeds x 200 trials puts the panel mean within about 0.05 bits; small enough to run on a slow
# shared host.
PANEL_SEEDS = (101, 102, 103)
PANEL_TRIALS = 200
PANEL_ID = "held-out:101-103x200"


@dataclass(frozen=True)
class HeldOut:
    effective_bits: float
    effective_bits_sd: float
    drift_bits: float
    drift_bits_sd: float
    fitness: float
    seeds: tuple[int, ...]
    n_trials: int
    evaluations: tuple[Evaluation, ...] = ()

    def row(self) -> dict:
        """A stored-row view: the candidate, the first panel evaluation's other fields, and the
        panel means for the scores."""
        e = self.evaluations[0]
        row = {**e.candidate.to_dict(), **{k: getattr(e, k) for k in (
            "rmse", "latency", "energy", "decoder_macs", "collisions", "null_ratio")}}
        row.update(effective_bits=self.effective_bits, drift_bits=self.drift_bits,
                   fitness=self.fitness, use_reference=int(e.candidate.use_reference),
                   null_control_ok=int(all(x.null_control_ok for x in self.evaluations)))
        return row

    def to_dict(self) -> dict:
        return {"effective_bits": self.effective_bits, "effective_bits_sd": self.effective_bits_sd,
                "drift_bits": self.drift_bits, "drift_bits_sd": self.drift_bits_sd,
                "fitness": self.fitness, "seeds": list(self.seeds), "n_trials": self.n_trials}


def held_out(c: Candidate, env: Environment, weights: Weights, seeds=PANEL_SEEDS,
             n_trials: int = PANEL_TRIALS) -> HeldOut:
    """Score ``c`` on each panel seed; report the mean and spread across seeds."""
    if env.seed in seeds:
        raise ValueError("the panel must not include the search seed")
    evs = [evaluate(c, replace(env, seed=s, n_trials=n_trials), weights) for s in seeds]
    eb = np.array([e.effective_bits for e in evs])
    db = np.array([e.drift_bits for e in evs])
    return HeldOut(float(eb.mean()), float(eb.std()), float(db.mean()), float(db.std()),
                   float(np.mean([e.fitness for e in evs])), tuple(seeds), n_trials, tuple(evs))
