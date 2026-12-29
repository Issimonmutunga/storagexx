"""SQLite persistence for discovery runs: every evaluation and every generation is kept.

This database is the evidence base for the feasibility assessment, so nothing is overwritten:
runs are append-only.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from storagexx.discovery.evaluate import Environment, Evaluation, Weights
from storagexx.discovery.search import GenerationRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started TEXT NOT NULL,
    environment TEXT NOT NULL,
    weights TEXT NOT NULL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    generation INTEGER NOT NULL,
    created TEXT NOT NULL,
    f1 INTEGER, f2 INTEGER, duration REAL, drive REAL, adc_bits INTEGER,
    effective_bits REAL, drift_bits REAL, rmse REAL, latency REAL, energy REAL,
    decoder_macs INTEGER, collisions INTEGER, null_ratio REAL, null_control_ok INTEGER,
    fitness REAL,
    payload TEXT NOT NULL,
    use_reference INTEGER DEFAULT 0, fr1 INTEGER, fr2 INTEGER, ref_drive REAL
);
CREATE INDEX IF NOT EXISTS ix_eval_run ON evaluations(run_id, fitness DESC);
CREATE TABLE IF NOT EXISTS generations (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    generation INTEGER NOT NULL,
    created TEXT NOT NULL,
    best_fitness REAL, median_fitness REAL, best_bits REAL, best_drift_bits REAL,
    evaluations_total INTEGER,
    PRIMARY KEY (run_id, generation)
);
"""

EVAL_COLUMNS = [
    "id", "run_id", "generation", "created", "f1", "f2", "duration", "drive", "adc_bits",
    "effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs", "collisions",
    "null_ratio", "null_control_ok", "fitness", "use_reference", "fr1", "fr2", "ref_drive",
]

# Columns added after the first release; older databases are migrated on open.
MIGRATIONS = {
    "use_reference": "INTEGER DEFAULT 0",
    "fr1": "INTEGER",
    "fr2": "INTEGER",
    "ref_drive": "REAL",
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            have = {r[1] for r in self._conn.execute("PRAGMA table_info(evaluations)")}
            for col, decl in MIGRATIONS.items():
                if col not in have:
                    self._conn.execute(f"ALTER TABLE evaluations ADD COLUMN {col} {decl}")
            self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # --- writes ------------------------------------------------------------------------

    def new_run(self, env: Environment, weights: Weights, note: str = "") -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO runs (started, environment, weights, note) VALUES (?, ?, ?, ?)",
                (_now(), json.dumps(env.to_dict()), json.dumps(weights.to_dict()), note),
            )
            return int(cur.lastrowid)

    def record(self, run_id: int, rec: GenerationRecord) -> None:
        now = _now()
        with self._lock, self._conn:
            for e in rec.new_evaluations:
                c = e.candidate
                self._conn.execute(
                    "INSERT INTO evaluations (run_id, generation, created, f1, f2, duration, "
                    "drive, adc_bits, effective_bits, drift_bits, rmse, latency, energy, "
                    "decoder_macs, collisions, null_ratio, null_control_ok, fitness, payload, "
                    "use_reference, fr1, fr2, ref_drive) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id, rec.generation, now, c.f1, c.f2, c.duration, c.drive,
                        c.adc_bits, e.effective_bits, e.drift_bits, e.rmse, e.latency,
                        e.energy, e.decoder_macs, e.collisions, e.null_ratio,
                        int(e.null_control_ok), e.fitness, json.dumps(e.to_dict()),
                        int(c.use_reference),
                        c.fr1 if c.use_reference else None,
                        c.fr2 if c.use_reference else None,
                        c.ref_drive if c.use_reference else None,
                    ),
                )
            total = self._conn.execute(
                "SELECT COUNT(*) FROM evaluations WHERE run_id = ?", (run_id,)
            ).fetchone()[0]
            self._conn.execute(
                "INSERT OR REPLACE INTO generations VALUES (?,?,?,?,?,?,?,?)",
                (
                    run_id, rec.generation, now, rec.best.fitness, rec.median_fitness,
                    rec.best.effective_bits, rec.best.drift_bits, total,
                ),
            )

    # --- reads -------------------------------------------------------------------------

    def latest_run(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        return self._run_dict(row) if row else None

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._run_dict(row) if row else None

    def list_runs(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
        return [self._run_dict(r) for r in rows]

    @staticmethod
    def _run_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "started": row["started"],
            "environment": json.loads(row["environment"]),
            "weights": json.loads(row["weights"]),
            "note": row["note"],
        }

    def generations(self, run_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM generations WHERE run_id = ? ORDER BY generation", (run_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def last_generation(self, run_id: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(generation) FROM generations WHERE run_id = ?", (run_id,)
            ).fetchone()
        return int(row[0] or 0)

    def evaluations(
        self, run_id: int, *, limit: int | None = None, order: str = "fitness"
    ) -> list[dict[str, Any]]:
        order_sql = {"fitness": "fitness DESC", "id": "id ASC", "recent": "id DESC"}.get(order)
        if order_sql is None:
            raise ValueError(f"unknown order: {order}")
        sql = f"SELECT {', '.join(EVAL_COLUMNS)} FROM evaluations WHERE run_id = ? ORDER BY {order_sql}"
        params: tuple = (run_id,)
        if limit:
            sql += " LIMIT ?"
            params = (run_id, limit)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def evaluation_objects(self, run_id: int) -> list[Evaluation]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload FROM evaluations WHERE run_id = ?", (run_id,)
            ).fetchall()
        return [Evaluation.from_dict(json.loads(r[0])) for r in rows]
