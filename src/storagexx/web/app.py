"""storagexx Discovery site: FastAPI backend with a background self-training loop."""

from __future__ import annotations

import csv
import io
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import fields
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from storagexx import __version__
from storagexx.discovery import (
    Environment,
    EvolutionarySearch,
    Store,
    Weights,
    assess,
    pareto_front,
)
from storagexx.discovery.store import EVAL_COLUMNS

STATIC = Path(__file__).parent / "static"


class Trainer:
    """Runs the evolutionary search in a daemon thread and records every generation."""

    def __init__(self, store: Store, *, pause: float = 0.05) -> None:
        self.store = store
        self.pause = pause
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.error: str | None = None
        run = store.latest_run()
        if run is None:
            self.new_run(Environment(), Weights())
        else:
            self._load(run)

    def _load(self, run: dict[str, Any]) -> None:
        env = Environment.from_dict(run["environment"])
        weights = Weights(**run["weights"])
        search = EvolutionarySearch(env, weights, seed=run["id"])
        evals = self.store.evaluation_objects(run["id"])
        if evals:
            search.resume(evals, self.store.last_generation(run["id"]))
        self.run_id = run["id"]
        self.search = search

    def new_run(self, env: Environment, weights: Weights, note: str = "") -> int:
        was_running = self.running
        self.stop()
        with self._lock:
            run_id = self.store.new_run(env, weights, note)
            self._load(self.store.get_run(run_id))
        if was_running:
            self.start()
        return run_id

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self.error = None
        self._thread = threading.Thread(target=self._loop, name="storagexx-trainer", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
        self._thread = None

    def step_once(self) -> None:
        with self._lock:
            rec = self.search.step()
            self.store.record(self.run_id, rec)

    def _loop(self) -> None:
        try:
            while not self._stop.is_set():
                self.step_once()
                self._stop.wait(self.pause)
        except Exception as exc:  # surface in /api/status rather than dying silently
            self.error = f"{type(exc).__name__}: {exc}"


class RunRequest(BaseModel):
    environment: dict[str, Any] = {}
    weights: dict[str, float] = {}
    note: str = ""


def _filter(cls: type, values: dict[str, Any]) -> dict[str, Any]:
    allowed = {f.name: f.type for f in fields(cls)}
    out: dict[str, Any] = {}
    for k, v in values.items():
        if k not in allowed:
            raise HTTPException(422, f"unknown parameter: {k}")
        if k == "resonances":
            try:
                out[k] = tuple((float(f), float(w), float(r)) for f, w, r in v)
            except (TypeError, ValueError) as err:
                raise HTTPException(422, "resonances must be [[freq, width, strength], ...]") from err
            continue
        out[k] = int(v) if k in ("n_trials", "seed", "drift_scenarios") else float(v)
    return out


def create_app(db_path: str | Path = "runs/discovery.sqlite", *, autostart: bool = True) -> FastAPI:
    store = Store(db_path)
    trainer = Trainer(store)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if autostart:
            trainer.start()
        yield
        trainer.stop()

    app = FastAPI(title="storagexx Discovery", version=__version__, lifespan=lifespan)
    app.state.trainer = trainer
    app.state.store = store

    def _run_id(run_id: int | None) -> int:
        rid = run_id or trainer.run_id
        if store.get_run(rid) is None:
            raise HTTPException(404, f"run {rid} not found")
        return rid

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        rid = trainer.run_id
        best = store.evaluations(rid, limit=1)
        return {
            "version": __version__,
            "running": trainer.running,
            "error": trainer.error,
            "run": store.get_run(rid),
            "generation": store.last_generation(rid),
            "evaluations": len(store.evaluations(rid)),
            "best": best[0] if best else None,
        }

    @app.post("/api/trainer/start")
    def start() -> dict[str, bool]:
        trainer.start()
        return {"running": True}

    @app.post("/api/trainer/stop")
    def stop() -> dict[str, bool]:
        trainer.stop()
        return {"running": False}

    @app.get("/api/runs")
    def runs() -> list[dict[str, Any]]:
        return store.list_runs()

    @app.post("/api/runs")
    def new_run(req: RunRequest) -> dict[str, Any]:
        env = Environment(**_filter(Environment, req.environment))
        weights = Weights(**_filter(Weights, req.weights))
        rid = trainer.new_run(env, weights, req.note)
        return {"run_id": rid}

    @app.get("/api/generations")
    def generations(run_id: int | None = None) -> list[dict[str, Any]]:
        return store.generations(_run_id(run_id))

    @app.get("/api/evaluations")
    def evaluations(
        run_id: int | None = None, limit: int | None = None, order: str = "fitness"
    ) -> list[dict[str, Any]]:
        if order not in ("fitness", "id", "recent"):
            raise HTTPException(422, "order must be fitness, id or recent")
        return store.evaluations(_run_id(run_id), limit=limit, order=order)

    @app.get("/api/pareto")
    def pareto(run_id: int | None = None) -> list[dict[str, Any]]:
        return pareto_front(store.evaluations(_run_id(run_id)))

    @app.get("/api/feasibility")
    def feasibility(run_id: int | None = None) -> dict[str, Any]:
        rid = _run_id(run_id)
        return assess(store.evaluations(rid), store.generations(rid))

    @app.get("/api/export.csv")
    def export_csv(run_id: int | None = None) -> StreamingResponse:
        rid = _run_id(run_id)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=EVAL_COLUMNS)
        writer.writeheader()
        writer.writerows(store.evaluations(rid, order="id"))
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="storagexx-run{rid}.csv"'},
        )

    @app.get("/api/export.json")
    def export_json(run_id: int | None = None) -> JSONResponse:
        rid = _run_id(run_id)
        payload = {
            "run": store.get_run(rid),
            "feasibility": assess(store.evaluations(rid), store.generations(rid)),
            "generations": store.generations(rid),
            "evaluations": store.evaluations(rid, order="id"),
        }
        return JSONResponse(
            payload,
            headers={"Content-Disposition": f'attachment; filename="storagexx-run{rid}.json"'},
        )

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def wait_for_generations(trainer: Trainer, n: int, timeout: float = 60.0) -> None:
    """Test helper: block until the trainer has recorded ``n`` generations."""
    deadline = time.monotonic() + timeout
    while trainer.store.last_generation(trainer.run_id) < n:
        if time.monotonic() > deadline:
            raise TimeoutError
        time.sleep(0.1)
