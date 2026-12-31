"""Training plans: a small, validated script that steers one session of the search.

A plan is what an outside planner (for example a language model reading the previous run)
may decide: where in the search space to look, how boldly to mutate, how long to run and
which setups to try first. It cannot change the physics, the environment or the scoring, and
every field is clamped to safe bounds, so a bad or hostile plan can waste a session but cannot
break the engine or the evidence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from storagexx.discovery.space import (
    BITS_MAX,
    BITS_MIN,
    DRIVE_MAX,
    DRIVE_MIN,
    DURATIONS,
    F_MAX,
    F_MIN,
    Candidate,
    repair,
)

MAX_GENERATIONS = 60
MAX_SEEDS = 8


def _num(d: dict, key: str, default: float, lo: float, hi: float, notes: list[str]) -> float:
    raw = d.get(key, default)
    try:
        v = float(raw)
    except (TypeError, ValueError):
        notes.append(f"{key}: not a number, used {default:g}")
        return default
    if not np.isfinite(v):
        notes.append(f"{key}: not finite, used {default:g}")
        return default
    clipped = float(np.clip(v, lo, hi))
    if clipped != v:
        notes.append(f"{key}: {v:g} outside [{lo:g}, {hi:g}], used {clipped:g}")
    return clipped


@dataclass(frozen=True)
class Focus:
    """Region of the search space a session concentrates on (inside the global bounds)."""

    f_min: int = F_MIN
    f_max: int = F_MAX
    durations: tuple[float, ...] = DURATIONS
    drive_min: float = DRIVE_MIN
    drive_max: float = DRIVE_MAX
    bits_min: int = BITS_MIN
    bits_max: int = BITS_MAX
    reference: str = "any"  # "any" | "on" | "off"

    def apply(self, c: Candidate) -> Candidate:
        """Move a candidate into the focus region, then enforce the physical constraints."""
        d = c.to_dict()
        for g in ("f1", "f2", "fr1", "fr2"):
            d[g] = int(np.clip(d[g], self.f_min, self.f_max))
        d["duration"] = min(self.durations, key=lambda x: abs(x - d["duration"]))
        d["drive"] = float(np.clip(d["drive"], self.drive_min, self.drive_max))
        d["ref_drive"] = float(np.clip(d["ref_drive"], self.drive_min, self.drive_max))
        d["adc_bits"] = int(np.clip(d["adc_bits"], self.bits_min, self.bits_max))
        if self.reference != "any":
            d["use_reference"] = self.reference == "on"
        # repair() keeps carriers distinct and windows whole, which can nudge a carrier a few
        # hertz outside the focus; physics wins over the plan.
        return repair(Candidate.from_dict(d))


@dataclass(frozen=True)
class Plan:
    generations: int = 20
    mutation_rate: float = 0.3
    population: int = 16
    focus: Focus = field(default_factory=Focus)
    seeds: tuple[Candidate, ...] = ()
    rationale: str = ""
    notes: tuple[str, ...] = ()  # what validation changed

    def to_dict(self) -> dict:
        d = asdict(self)
        d["seeds"] = [s.to_dict() for s in self.seeds]
        d["focus"]["durations"] = list(self.focus.durations)
        d["notes"] = list(self.notes)
        return d

    @classmethod
    def from_dict(cls, d: Any) -> Plan:
        """Validate an untrusted plan (e.g. parsed model output), clamping every field."""
        notes: list[str] = []
        if not isinstance(d, dict):
            return cls(notes=("plan was not an object; used defaults",))
        gens = int(_num(d, "generations", 20, 1, MAX_GENERATIONS, notes))
        rate = _num(d, "mutation_rate", 0.3, 0.05, 0.9, notes)
        pop = int(_num(d, "population", 16, 8, 32, notes))

        f = d.get("focus") if isinstance(d.get("focus"), dict) else {}
        f_min = int(_num(f, "f_min", F_MIN, F_MIN, F_MAX, notes))
        f_max = int(_num(f, "f_max", F_MAX, F_MIN, F_MAX, notes))
        if f_max - f_min < 10:
            mid = (f_min + f_max) // 2
            f_min, f_max = max(F_MIN, mid - 10), min(F_MAX, mid + 10)
            notes.append(f"focus frequency band too narrow, widened to {f_min}-{f_max} Hz")
        durs = f.get("durations", list(DURATIONS))
        durations = tuple(sorted({float(x) for x in durs if _is_num(x) and float(x) in DURATIONS}))
        if not durations:
            durations = DURATIONS
            notes.append("focus durations invalid, used all")
        drive_min = _num(f, "drive_min", DRIVE_MIN, DRIVE_MIN, DRIVE_MAX, notes)
        drive_max = _num(f, "drive_max", DRIVE_MAX, DRIVE_MIN, DRIVE_MAX, notes)
        if drive_max < drive_min:
            drive_min, drive_max = drive_max, drive_min
        bits_min = int(_num(f, "bits_min", BITS_MIN, BITS_MIN, BITS_MAX, notes))
        bits_max = int(_num(f, "bits_max", BITS_MAX, BITS_MIN, BITS_MAX, notes))
        if bits_max < bits_min:
            bits_min, bits_max = bits_max, bits_min
        ref = f.get("reference", "any")
        if ref not in ("any", "on", "off"):
            notes.append(f"focus reference {ref!r} unknown, used 'any'")
            ref = "any"
        focus = Focus(f_min, f_max, durations, drive_min, drive_max, bits_min, bits_max, ref)

        seeds = []
        raw_seeds = d.get("seeds", [])
        if not isinstance(raw_seeds, list):
            raw_seeds = []
        for s in raw_seeds[:MAX_SEEDS]:
            try:
                seeds.append(focus.apply(Candidate.from_dict(s)))
            except (KeyError, TypeError, ValueError):
                notes.append("dropped an invalid seed setup")
        if len(raw_seeds) > MAX_SEEDS:
            notes.append(f"kept the first {MAX_SEEDS} seed setups")

        rationale = str(d.get("rationale", ""))[:400]
        return cls(gens, rate, pop, focus, tuple(seeds), rationale, tuple(notes))


def _is_num(x: Any) -> bool:
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False
