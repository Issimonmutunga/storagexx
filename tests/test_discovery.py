import numpy as np
import pytest

from storagexx.discovery import (
    Candidate,
    Environment,
    EvolutionarySearch,
    Store,
    Weights,
    assess,
    evaluate,
    pareto_front,
)
from storagexx.discovery.space import (
    BITS_MAX,
    BITS_MIN,
    DRIVE_MAX,
    DRIVE_MIN,
    DURATIONS,
    F_MAX,
    F_MIN,
    crossover,
    mutate,
    random_candidate,
    repair,
)

FAST = Environment(n_trials=12)


def _valid(c: Candidate) -> bool:
    return (
        F_MIN <= c.f1 <= F_MAX
        and F_MIN <= c.f2 <= F_MAX
        and c.f1 != c.f2
        and c.duration in DURATIONS
        and DRIVE_MIN <= c.drive <= DRIVE_MAX
        and BITS_MIN <= c.adc_bits <= BITS_MAX
        and float((c.f1 + c.f2) * c.duration).is_integer()
    )


def test_random_mutated_and_crossed_candidates_stay_valid():
    rng = np.random.default_rng(0)
    for _ in range(300):
        a, b = random_candidate(rng), random_candidate(rng)
        assert _valid(a) and _valid(mutate(a, rng)) and _valid(crossover(a, b, rng))


def test_repair_fixes_equal_carriers_and_window():
    c = repair(Candidate(f1=50, f2=50, duration=0.5, drive=10.0, adc_bits=40))
    assert _valid(c)


def test_evaluation_is_deterministic_and_passes_null_control():
    c = Candidate(30, 42, 1.0, 1.0, 12)
    e1, e2 = evaluate(c, FAST, Weights()), evaluate(c, FAST, Weights())
    assert e1.fitness == e2.fitness
    assert e1.null_control_ok and e1.null_ratio > 0.9
    assert e1.drift_bits < e1.effective_bits  # drift without recalibration costs precision


def test_collisions_are_penalised():
    clean = evaluate(Candidate(30, 42, 1.0, 2.0, 14), FAST, Weights())
    collided = evaluate(Candidate(30, 60, 1.0, 2.0, 14), FAST, Weights())
    assert collided.collisions > 0 and clean.collisions == 0
    assert collided.effective_bits < clean.effective_bits


def test_search_is_elitist_and_improves():
    s = EvolutionarySearch(FAST, pop_size=6, n_children=6, seed=1)
    best = [s.step().best.fitness for _ in range(5)]
    assert all(b2 >= b1 for b1, b2 in zip(best, best[1:], strict=False))
    assert best[-1] > best[0] or best[-1] == pytest.approx(best[0])


def test_store_roundtrip_and_resume(tmp_path):
    store = Store(tmp_path / "d.sqlite")
    rid = store.new_run(FAST, Weights(), "test")
    s = EvolutionarySearch(FAST, pop_size=4, n_children=4, seed=0)
    for _ in range(3):
        store.record(rid, s.step())
    assert store.last_generation(rid) == 3
    evals = store.evaluation_objects(rid)
    assert len(evals) == len(store.evaluations(rid)) >= 4

    resumed = EvolutionarySearch(FAST, pop_size=4, n_children=4, seed=0)
    resumed.resume(evals, store.last_generation(rid))
    assert resumed.population[0].fitness == pytest.approx(s.population[0].fitness)
    assert resumed.step().generation == 4


def test_pareto_front_removes_dominated():
    evals = [
        {"id": 1, "effective_bits": 10, "latency": 1, "energy": 1},
        {"id": 2, "effective_bits": 9, "latency": 1, "energy": 2},  # dominated by 1
        {"id": 3, "effective_bits": 12, "latency": 2, "energy": 1},
    ]
    assert {e["id"] for e in pareto_front(evals)} == {1, 3}


def test_assessment_is_pending_until_enough_evidence(tmp_path):
    store = Store(tmp_path / "d.sqlite")
    rid = store.new_run(FAST, Weights())
    s = EvolutionarySearch(FAST, pop_size=4, n_children=4, seed=0)
    store.record(rid, s.step())
    report = assess(store.evaluations(rid), store.generations(rid))
    statuses = {c["key"]: c["status"] for c in report["criteria"]}
    assert statuses["evidence"] == "pending"
    assert statuses["convergence"] == "pending"
    assert statuses["attribution"] == "pass"
    assert statuses["readout"] == "fail"
    assert report["verdict"].startswith("Provisional")


def test_assessment_empty():
    assert assess([], [])["criteria"] == []


# --- reference channel -------------------------------------------------------------------


def test_reference_candidates_satisfy_constraints():
    rng = np.random.default_rng(3)
    for _ in range(300):
        c = mutate(random_candidate(rng), rng)
        assert _valid(c)
        assert len({c.f1, c.f2, c.fr1, c.fr2}) == 4
        assert c.fr1 + c.fr2 != c.f1 + c.f2
        assert float((c.fr1 + c.fr2) * c.duration).is_integer()


def test_candidate_from_old_dict_defaults_to_no_reference():
    c = Candidate.from_dict({"f1": 30, "f2": 42, "duration": 1.0, "drive": 1.0, "adc_bits": 12})
    assert c.use_reference is False


def test_reference_lifts_drift_robust_precision():
    plain = evaluate(Candidate(30, 42, 1.0, 2.0, 14), FAST, Weights())
    ref = evaluate(Candidate(30, 42, 1.0, 2.0, 14, True, 47, 59, 2.0), FAST, Weights())
    assert ref.collisions == 0 and ref.null_control_ok
    assert plain.drift_bits < 6 < ref.drift_bits
    assert ref.decoder_macs > plain.decoder_macs and ref.energy > plain.energy


def test_drift_weight_selects_worst_case_precision():
    from storagexx.discovery.evaluate import fitness

    assert fitness(12, 5, 1, 1, Weights(drift=1.0)) == pytest.approx(5)
    assert fitness(12, 5, 1, 1, Weights(drift=0.0)) == pytest.approx(12)


RES = Environment(n_trials=12, resonances=((200.0, 20.0, 4.0),), res_shift=5.0)


def test_resonance_penalises_reference_near_peak():
    near = evaluate(Candidate(30, 42, 1.0, 2.0, 14, True, 5, 68, 2.0), RES, Weights())
    peak = evaluate(Candidate(30, 42, 1.0, 2.0, 14, True, 5, 155, 2.0), RES, Weights())
    assert near.drift_bits > peak.drift_bits + 3


def test_resonance_drift_never_beats_flat_medium():
    # Shifting the resonance only adds drift on top of the uniform chi2 drift.
    for f1, f2 in [(30, 42), (60, 140), (5, 10)]:
        plain = evaluate(Candidate(f1, f2, 1.0, 2.0, 14), RES, Weights())
        flat = evaluate(Candidate(f1, f2, 1.0, 2.0, 14), FAST, Weights())
        assert plain.drift_bits <= flat.drift_bits + 0.05


def test_environment_from_old_dict_ignores_retired_keys():
    env = Environment.from_dict({"chi2": 0.3, "dispersion": 1.0, "dispersion_f0": 100.0})
    assert env.chi2 == 0.3 and env.resonances == ()
    old = Environment.from_dict({"res_strength": 4.0, "res_shift": 5.0})
    assert old.resonances == ((200.0, 20.0, 4.0),) and old.res_shift == 5.0


def test_repair_never_gives_reference_the_data_readout():
    rng = np.random.default_rng(11)
    for _ in range(3000):
        f1, f2 = (int(x) for x in rng.integers(5, 161, 2))
        fr1 = int(rng.integers(5, 161))
        dur = float(rng.choice([0.5, 1.0, 2.0, 4.0]))
        c = repair(Candidate(f1, f2, dur, 1.0, 12, True, fr1, f1 + f2 - fr1, 1.0))
        assert c.fr1 + c.fr2 != c.f1 + c.f2
        assert len({c.f1, c.f2, c.fr1, c.fr2}) == 4



MULTI = Environment(
    n_trials=12,
    resonances=((120.0, 15.0, 3.0), (200.0, 20.0, 4.0), (290.0, 25.0, 2.0)),
    res_shift=5.0, res_width_drift=0.1, res_strength_drift=0.1,
)


def test_drift_scenarios_are_fixed_corners_including_aligned_extremes():
    sc = MULTI.drift_scenarios_list()
    assert len(sc) == MULTI.drift_scenarios and sc == MULTI.drift_scenarios_list()
    assert sc[0] == (0.05, ((5.0, 0.1, 0.1),) * 3)
    assert sc[1] == (-0.05, ((-5.0, -0.1, -0.1),) * 3)
    for chi, res in sc:
        assert abs(chi) == 0.05
        assert all(abs(a) == m for r in res for a, m in zip(r, (5.0, 0.1, 0.1), strict=True))


def test_multi_resonance_rewards_reference_next_to_data():
    near = evaluate(Candidate(30, 42, 1.0, 2.0, 14, True, 5, 68, 2.0), MULTI, Weights())
    plain = evaluate(Candidate(30, 42, 1.0, 2.0, 14), MULTI, Weights())
    assert near.drift_bits > 6 > plain.drift_bits


def test_environment_round_trips_through_json():
    import json

    env = Environment.from_dict(json.loads(json.dumps(MULTI.to_dict())))
    assert env == MULTI
