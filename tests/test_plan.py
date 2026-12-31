import numpy as np

from storagexx.discovery import Environment, Weights
from storagexx.discovery.plan import MAX_GENERATIONS, Focus, Plan
from storagexx.discovery.search import EvolutionarySearch
from storagexx.discovery.space import Candidate, random_candidate

FAST = Environment(n_trials=12)


def test_plan_clamps_hostile_values():
    p = Plan.from_dict({
        "generations": 10_000, "mutation_rate": -3, "population": "lots",
        "focus": {"f_min": -50, "f_max": 9999, "durations": [0.25, 7, "x"], "reference": "maybe",
                  "drive_min": 9, "drive_max": 0.01, "bits_min": 99, "bits_max": 2},
        "seeds": [{"f1": 30}, {"f1": 30, "f2": 42, "duration": 1, "drive": 1, "adc_bits": 12}] * 6,
        "rationale": "x" * 1000,
    })
    assert p.generations == MAX_GENERATIONS and 0.05 <= p.mutation_rate <= 0.9
    assert p.population == 16 and p.focus.reference == "any"
    assert p.focus.durations == (0.5, 1.0, 2.0, 4.0)
    assert p.focus.drive_min <= p.focus.drive_max and p.focus.bits_min <= p.focus.bits_max
    assert len(p.seeds) <= 8 and len(p.rationale) == 400 and p.notes


def test_plan_from_non_object_falls_back_to_defaults():
    assert Plan.from_dict("rm -rf /").generations == Plan().generations
    assert Plan.from_dict(None).notes


def test_focus_keeps_candidates_in_region_and_valid():
    focus = Focus(f_min=40, f_max=90, durations=(1.0, 2.0), drive_min=1.0, drive_max=2.0,
                  bits_min=12, bits_max=14, reference="on")
    rng = np.random.default_rng(0)
    for _ in range(300):
        c = focus.apply(random_candidate(rng))
        assert c.use_reference and c.duration in (1.0, 2.0) and 12 <= c.adc_bits <= 14
        assert 1.0 <= c.drive <= 2.0
        assert len({c.f1, c.f2, c.fr1, c.fr2}) == 4 and c.fr1 + c.fr2 != c.f1 + c.f2
        assert 35 <= min(c.f1, c.f2) and max(c.f1, c.f2) <= 95  # repair may nudge slightly


def test_planned_search_uses_focus_and_seeds():
    plan = Plan.from_dict({"generations": 2, "mutation_rate": 0.5,
                           "focus": {"f_min": 60, "f_max": 120, "reference": "on"},
                           "seeds": [{"f1": 70, "f2": 90, "duration": 1, "drive": 2,
                                      "adc_bits": 14, "use_reference": True, "fr1": 69, "fr2": 92}]})
    s = EvolutionarySearch(FAST, Weights(), pop_size=6, n_children=6, seed=1,
                           mutation_rate=plan.mutation_rate, focus=plan.focus.apply)
    new = s.seed_candidates(plan.seeds)
    assert len(new) == 1 and new[0].candidate.use_reference
    for _ in range(plan.generations):
        rec = s.step()
    assert all(e.candidate.use_reference for e in rec.new_evaluations)


def test_plan_round_trips():
    p = Plan.from_dict({"generations": 5, "seeds": [Candidate(30, 42, 1.0, 1.0, 12).to_dict()]})
    assert Plan.from_dict(p.to_dict()).to_dict() == p.to_dict()


def test_robust_seeds_picks_distinct_most_robust_passing_rows():
    from storagexx.discovery import robust_seeds

    base = {"f1": 50, "f2": 70, "duration": 1.0, "drive": 2.0, "adc_bits": 12}
    rows = [
        {**base, "drift_bits": 9.0, "fitness": 9.0, "null_control_ok": True},
        {**base, "drift_bits": 9.0, "fitness": 8.0, "null_control_ok": True},  # duplicate setup
        {**base, "f1": 60, "drift_bits": 11.0, "fitness": 10.0, "null_control_ok": False},
        {**base, "f1": 40, "drift_bits": 7.0, "fitness": 7.0, "null_control_ok": True},
    ]
    seeds = robust_seeds(rows, 5)
    assert [c.f1 for c in seeds] == [50, 40]
