"""Turn stored discovery data into a feasibility assessment.

Each criterion has a stated threshold and a status: ``pass``, ``partial``, ``fail`` or
``pending`` (not enough evidence yet). Thresholds are deliberately explicit so the verdict can
be argued with: change them here, not in the UI.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

PRECISION_TARGET = 8.0  # bits: int8-class inference precision
PRECISION_PARTIAL = 6.0
DRIFT_TARGET = 6.0
DRIFT_PARTIAL = 4.0
MIN_EVALUATIONS = 200
CONVERGENCE_WINDOW = 15
CONVERGENCE_EPS = 0.05


@dataclass(frozen=True)
class Criterion:
    key: str
    name: str
    status: str  # pass | partial | fail | pending
    value: str
    threshold: str
    finding: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def pareto_front(evals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Non-dominated evaluations: maximise effective bits, minimise latency and energy."""
    front = []
    for e in evals:
        dominated = False
        for o in evals:
            if o is e:
                continue
            better_or_equal = (
                o["effective_bits"] >= e["effective_bits"]
                and o["latency"] <= e["latency"]
                and o["energy"] <= e["energy"]
            )
            strictly = (
                o["effective_bits"] > e["effective_bits"]
                or o["latency"] < e["latency"]
                or o["energy"] < e["energy"]
            )
            if better_or_equal and strictly:
                dominated = True
                break
        if not dominated:
            front.append(e)
    return sorted(front, key=lambda e: (e["latency"], e["energy"]))


def _grade(value: float, target: float, partial: float) -> str:
    if value >= target:
        return "pass"
    return "partial" if value >= partial else "fail"


def assess(evals: list[dict[str, Any]], generations: list[dict[str, Any]],
           held_out: dict[str, dict] | None = None) -> dict[str, Any]:
    """``held_out`` optionally maps ``precision`` / ``drift`` / ``plain`` to held-out scores
    (see :mod:`storagexx.discovery.validate`) of the setups that scored best on each in the
    search. When given, the precision and drift criteria are graded on them, not on the
    search's own (optimistically biased) scores."""
    if not evals:
        return {"verdict": "No data yet: start the trainer.", "criteria": [], "evidence": {}}

    held_out = held_out or {}
    search_bits = max(e["effective_bits"] for e in evals)
    search_drift = max(e["drift_bits"] for e in evals)
    best_bits = held_out["precision"]["effective_bits"] if "precision" in held_out else search_bits
    best_drift = held_out["drift"]["drift_bits"] if "drift" in held_out else search_drift

    def held_note(search: float, key: str) -> str:
        if key not in held_out:
            return ""
        h = held_out[key]
        return (f" Held out: re-scored on {len(h['seeds'])} unseen noise seeds x {h['n_trials']} "
                f"trials (the search scored it {search:.1f} bits on its own test).")
    best = max(evals, key=lambda e: e["fitness"])
    n = len(evals)
    criteria: list[Criterion] = []

    criteria.append(Criterion(
        "precision", "Precision under noise", _grade(best_bits, PRECISION_TARGET, PRECISION_PARTIAL),
        f"{best_bits:.1f} bits", f">= {PRECISION_TARGET:g} bits",
        "Best effective resolution found with detector noise, ADC and parasitic nonlinearity."
        + held_note(search_bits, "precision"),
    ))
    robust = max(evals, key=lambda e: e["drift_bits"])
    with_ref = [e for e in evals if e.get("use_reference")]
    without_ref = [e for e in evals if not e.get("use_reference")]
    if robust.get("use_reference"):
        best_plain = max((e["drift_bits"] for e in without_ref), default=float("nan"))
        if "plain" in held_out:
            best_plain = held_out["plain"]["drift_bits"]
        drift_finding = (
            f"Worst-case bits when chi2 drifts. The most robust setup uses a reference channel "
            f"(best without one: {best_plain:.1f} bits), at the cost of extra carriers and a "
            f"second lock-in ({robust['decoder_macs']} MACs). Its reference readout sits "
            f"{abs(robust['fr1'] + robust['fr2'] - robust['f1'] - robust['f2']):g} Hz from the "
            "data readout; under dispersive drift, the closer the better."
        )
    elif with_ref:
        drift_finding = ("Worst-case bits when chi2 drifts. Reference channels were tried but did "
                         "not beat calibrated-only setups in this environment.")
    else:
        drift_finding = ("Worst-case bits when chi2 drifts after calibration. A shortfall means "
                         "the hardware needs continuous recalibration or a reference channel.")
    criteria.append(Criterion(
        "drift", "Robustness to chi2 drift", _grade(best_drift, DRIFT_TARGET, DRIFT_PARTIAL),
        f"{best_drift:.1f} bits", f">= {DRIFT_TARGET:g} bits",
        drift_finding + held_note(search_drift, "drift"),
    ))
    null_ok = all(e["null_control_ok"] for e in evals)
    criteria.append(Criterion(
        "attribution", "Computation attributable to the medium",
        "pass" if null_ok else "fail",
        f"{sum(bool(e['null_control_ok']) for e in evals)}/{n} null controls passed",
        "all pass",
        "With chi2 removed, the same encoder and decoder must not produce a*b.",
    ))
    macs = min(e["decoder_macs"] for e in evals)
    criteria.append(Criterion(
        "readout", "Readout cost vs digital multiply", "fail" if macs > 10 else "pass",
        f"{macs} MACs per product", "<= 10 MACs (a digital multiply is 1)",
        "As modelled, digital lock-in readout costs far more than the multiply it replaces. "
        "Study 002 (preregistered) finds parallel digital readout cannot get below ~40 MACs "
        "per product; analog demodulation (2 digital operations per product) keeps >= 6 bits "
        "through drift if the analog parts are accurate to about 0.25%.",
    ))
    top = sorted(evals, key=lambda e: e["fitness"], reverse=True)[:10]
    clean = sum(e["collisions"] == 0 for e in top)
    criteria.append(Criterion(
        "encoding", "Encoding hygiene (top 10)", "pass" if clean == len(top) else "partial",
        f"{clean}/{len(top)} collision-free", "all collision-free",
        "Whether the search learned to avoid carriers whose mixing products hit f1+f2.",
    ))
    if len(generations) >= CONVERGENCE_WINDOW:
        recent = generations[-CONVERGENCE_WINDOW:]
        gain = recent[-1]["best_fitness"] - recent[0]["best_fitness"]
        status = "pass" if gain < CONVERGENCE_EPS else "partial"
        value = f"+{gain:.3f} over last {CONVERGENCE_WINDOW} generations"
    else:
        status, value = "pending", f"{len(generations)}/{CONVERGENCE_WINDOW} generations"
    criteria.append(Criterion(
        "convergence", "Search convergence", status, value, f"gain < {CONVERGENCE_EPS}",
        "Results are provisional until the search stops finding better configurations.",
    ))
    criteria.append(Criterion(
        "evidence", "Evidence volume", "pass" if n >= MIN_EVALUATIONS else "pending",
        f"{n} evaluations", f">= {MIN_EVALUATIONS}",
        "Number of distinct configurations simulated in this run.",
    ))

    by_key = {c.key: c.status for c in criteria}
    if "pending" in (by_key["convergence"], by_key["evidence"]):
        verdict = "Provisional: keep training until convergence and evidence criteria pass."
    elif by_key["precision"] == "pass" and by_key["drift"] == "pass" and by_key["attribution"] == "pass":
        ref_note = " with a reference channel" if robust.get("use_reference") else ""
        verdict = (f"Precise and drift-robust{ref_note} in this model, so plausible as a "
                   "computing primitive; digital readout costs too much, so it needs "
                   "analog readout (study 002).")
    elif by_key["precision"] == "pass":
        verdict = ("Precise when calibrated, but not robust: feasibility depends on solving "
                   "drift (recalibration or reference channel) and readout cost.")
    else:
        verdict = "Not feasible in this environment: precision target not reached."

    return {
        "verdict": verdict,
        "held_out": held_out,
        "criteria": [c.to_dict() for c in criteria],
        "evidence": {
            "evaluations": n,
            "generations": len(generations),
            "best": best,
        },
        "caveat": "Idealised simulation: instantaneous, lossless point medium; no dispersion, "
                  "phase matching or fabrication variance. Dispersion, if set, is a sum of "
                  "Lorentzian chi2 resonances whose drift is sampled at a few corner "
                  "scenarios; a reference channel cancels drift only to the "
                  "extent it is the same at the data and reference frequencies. Not "
                  "experimental evidence.",
    }
