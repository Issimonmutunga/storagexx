"""Shared run: one calibration run that every lending device continues.

Each device runs a session in its own browser, then posts the setups it found. The server
trusts nothing but the setups' genes: it repairs each one into the search space and
re-evaluates it with this package, so scores in the shared run are always computed here, by
the same code. Scores are taken on the held-out panel (noise seeds the search never uses, see
:mod:`storagexx.discovery.validate`): devices select on one seed and the run ranks on others,
so it cannot fill up with setups that merely suited the search's test. Checking is slow on a
small host, so sessions are queued and checked in the background; a device polls for the
outcome. The run is kept in memory and written to a JSON file on its own branch of a
GitHub repository, so it survives restarts on hosts without a disk (such as Render's free
tier) and every change is a commit.

Run locally::

    uvicorn storagexx.shared:app --port 8010

Environment:

    GITHUB_TOKEN     fine-grained token with Contents read/write on GITHUB_REPO only
                     (without it the run lives in memory only, for local testing)
    GITHUB_REPO      owner/name, default Issimonmutunga/storagexx
    SHARED_BRANCH    default shared-run (created from the default branch if missing)
    SHARED_PATH      default shared/run.json
    ALLOWED_ORIGINS  comma-separated, default the GitHub Pages site plus localhost
    REFERENCE_PATH   starting run, default site/data/reference.json in this repository
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from storagexx.discovery.evaluate import Environment, Weights, evaluate
from storagexx.discovery.space import Candidate, repair
from storagexx.discovery.validate import PANEL_ID, PANEL_SEEDS, PANEL_TRIALS, held_out

log = logging.getLogger("storagexx.shared")

ROOT = Path(__file__).resolve().parents[2]


def default_reference() -> Path:
    """The starting run: next to the source when editable, else in the working directory
    (a host such as Render installs the package into site-packages and runs from the repo)."""
    for base in (ROOT, Path.cwd()):
        path = base / "site" / "data" / "reference.json"
        if path.exists():
            return path
    raise FileNotFoundError("site/data/reference.json not found; set REFERENCE_PATH")
GENES = ["f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive"]
SCORES = ["effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs",
          "collisions", "null_ratio", "null_control_ok", "fitness"]
KEEP_ROWS, KEEP_HISTORY, KEEP_PLANS = 32, 50, 20
SCREEN_PER_SESSION = 8  # claimed setups re-scored on the search seed (cheap)
VERIFY_PER_SESSION = 3  # of those, the best re-scored on the held-out panel
KEEP_JOBS = 200
MAX_SETUPS, MAX_SECONDS = 5000, 900.0
MIN_INTERVAL_S = 20.0  # per client address, between sessions


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def setup_key(r: dict) -> tuple:
    base = (int(r["f1"]), int(r["f2"]), float(r["duration"]), round(float(r["drive"]), 4),
            int(r["adc_bits"]))
    if not r.get("use_reference"):
        return base
    return (*base, int(r["fr1"]), int(r["fr2"]), round(float(r["ref_drive"]), 4))


def score(genes: dict, env: Environment, weights: Weights) -> dict:
    """Repair the genes into the search space and evaluate them on the search seed (a screen)."""
    c = repair(Candidate.from_dict(genes))
    e = evaluate(c, env, weights)
    row = {**c.to_dict(), **{k: getattr(e, k) for k in SCORES}}
    row["use_reference"] = int(row["use_reference"])
    row["null_control_ok"] = int(row["null_control_ok"])
    return row


def score_held_out(genes: dict, env: Environment, weights: Weights) -> dict:
    """Repair the genes and score them on the held-out panel. Returns a row."""
    return held_out(repair(Candidate.from_dict(genes)), env, weights).row()


def reference_rows(ref: dict, env: Environment, weights: Weights) -> list[dict]:
    """The reference run's top setups with held-out scores (exported with the reference, so
    starting needs no computation; scored here only if the export lacks them)."""
    rows = []
    for r in ref["top"]:
        h = r.get("held_out")
        if h and list(h.get("seeds", [])) == list(PANEL_SEEDS) and h.get("n_trials") == PANEL_TRIALS:
            row = {k: r[k] for k in (*GENES, *SCORES)}
            row.update(effective_bits=h["effective_bits"], drift_bits=h["drift_bits"],
                       fitness=h["fitness"])
            rows.append(row)
        else:
            rows.append(score_held_out(r, env, weights))
    return merge_rows([], rows)


def clean(text: Any, limit: int) -> str:
    s = " ".join(str(text or "").split())
    return "".join(ch for ch in s if ch.isprintable())[:limit]


# ---------- the run ---------------------------------------------------------------------------


class SharedRun:
    """The run state, in the same shape the site keeps locally (version 1)."""

    def __init__(self, state: dict):
        self.state = state
        self.env = Environment.from_dict(state["env"])
        self.weights = Weights(**state["weights"])
        self.lock = threading.Lock()

    @classmethod
    def from_reference(cls, ref: dict) -> SharedRun:
        env = Environment.from_dict(ref["run"]["environment"])
        weights = Weights(**ref["run"]["weights"])
        rows = reference_rows(ref, env, weights)
        last = ref["generations"][-1]
        state = {
            "version": 1,
            "origin": f"reference run {ref['run']['id']} "
                      f"({ref['summary']['evaluations']:,} setups, {ref['summary']['generations']} rounds)",
            "env": ref["run"]["environment"],
            "weights": ref["run"]["weights"],
            "generation": last["generation"],
            "base": {"setups": ref["summary"]["evaluations"], "fitness": rows[0]["fitness"]},
            "rows": rows,
            "best": rows[0],
            "history": [{"at": now(), "fitness": rows[0]["fitness"],
                         "drift_bits": rows[0]["drift_bits"], "by": "reference"}],
            "totals": {"sessions": 0, "setups": 0, "seconds": 0.0},
            "plans": [],
            "shared": {"rev": 0, "updated": now()},
            "scoring": PANEL_ID,
        }
        return cls(state)

    def migrated_from(self, old: dict) -> SharedRun:
        """Carry an older run's effort and history over to this freshly scored one."""
        s = self.state
        for k in ("totals", "plans"):
            s[k] = old.get(k, s[k])
        s["history"] = (old.get("history", []) + s["history"])[-KEEP_HISTORY:]
        s["history"][-1]["by"] = f"re-scored ({PANEL_ID})"
        s["shared"] = {"rev": old.get("shared", {}).get("rev", 0) + 1, "updated": now()}
        return self

    def add_session(self, rows: list[dict], setups: int, seconds: float, plan: dict) -> dict:
        """Verify a device's setups, merge them in and return what changed.

        Screen: up to ``SCREEN_PER_SESSION`` claimed setups are re-scored on the search seed
        (claimed scores are never used beyond ordering). Verify: the best few of those are
        scored on the held-out panel, and only those scores enter the run."""
        claimed = sorted(rows, key=lambda r: float(r.get("fitness") or 0.0), reverse=True)
        screened, seen = [], set()
        for r in claimed:
            try:
                genes = {k: r[k] for k in GENES}
                key = setup_key(genes)
            except (KeyError, TypeError, ValueError):
                continue
            if key in seen:
                continue
            seen.add(key)
            try:
                screened.append(score(genes, self.env, self.weights))
            except (AssertionError, TypeError, ValueError):
                continue
            if len(screened) >= SCREEN_PER_SESSION:
                break
        screened = [r for r in screened if r["null_control_ok"]]
        screened.sort(key=lambda r: r["fitness"], reverse=True)
        verified = [score_held_out(r, self.env, self.weights) for r in screened[:VERIFY_PER_SESSION]]
        with self.lock:
            s = self.state
            before = s["best"]["fitness"]
            s["rows"] = merge_rows(s["rows"], verified)
            s["best"] = s["rows"][0]
            gained = s["best"]["fitness"] - before
            t = s["totals"]
            t["sessions"] += 1
            t["setups"] += max(0, min(int(setups), MAX_SETUPS))
            t["seconds"] += max(0.0, min(float(seconds), MAX_SECONDS))
            at = now()
            point = {"at": at, "fitness": s["best"]["fitness"],
                     "drift_bits": s["best"]["drift_bits"], "by": "device"}
            s["history"] = (s["history"] + [point])[-KEEP_HISTORY:]
            s["plans"] = (s["plans"] + [{
                "at": at, "by": clean(plan.get("by"), 48) or "device",
                "rationale": clean(plan.get("rationale"), 160), "gained": gained,
                "setups": max(0, min(int(setups), MAX_SETUPS)),
                "focusText": clean(plan.get("focusText"), 160),
            }])[-KEEP_PLANS:]
            s["shared"] = {"rev": s["shared"]["rev"] + 1, "updated": at}
            return {"verified": verified, "gained": gained, "state": json.loads(json.dumps(s))}

    def snapshot(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.state))


def merge_rows(old: list[dict], new: list[dict]) -> list[dict]:
    best: dict[tuple, dict] = {}
    for r in [*old, *new]:
        k = setup_key(r)
        if k not in best or r["fitness"] > best[k]["fitness"]:
            best[k] = r
    ok = [r for r in best.values() if r.get("null_control_ok")]
    return sorted(ok, key=lambda r: r["fitness"], reverse=True)[:KEEP_ROWS]


# ---------- persistence -----------------------------------------------------------------------


class GitHubFile:
    """One JSON file on one branch, through the GitHub contents API (standard library only)."""

    def __init__(self, token: str, repo: str, branch: str, path: str):
        self.token, self.repo, self.branch, self.path = token, repo, branch, path
        self.sha: str | None = None

    def _call(self, method: str, url: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            f"https://api.github.com{url}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "storagexx-shared-run"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read() or b"{}")

    def ensure_branch(self) -> None:
        try:
            self._call("GET", f"/repos/{self.repo}/git/ref/heads/{self.branch}")
        except urllib.error.HTTPError as err:
            if err.code != 404:
                raise
            default = self._call("GET", f"/repos/{self.repo}")["default_branch"]
            head = self._call("GET", f"/repos/{self.repo}/git/ref/heads/{default}")["object"]["sha"]
            self._call("POST", f"/repos/{self.repo}/git/refs",
                       {"ref": f"refs/heads/{self.branch}", "sha": head})

    def load(self) -> dict | None:
        try:
            d = self._call("GET", f"/repos/{self.repo}/contents/{self.path}?ref={self.branch}")
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            raise
        self.sha = d["sha"]
        return json.loads(base64.b64decode(d["content"]))

    def save(self, state: dict, message: str) -> None:
        body = {"message": message, "branch": self.branch,
                "content": base64.b64encode(json.dumps(state, indent=1).encode()).decode()}
        for attempt in range(2):
            if self.sha:
                body["sha"] = self.sha
            try:
                url = f"/repos/{self.repo}/contents/{self.path}"
                self.sha = self._call("PUT", url, body)["content"]["sha"]
                return
            except urllib.error.HTTPError as err:
                if err.code not in (409, 422) or attempt:
                    raise
                self.load()  # someone else wrote; refresh the sha and write ours on top


class Saver:
    """Writes the latest snapshot in the background, coalescing bursts into one commit."""

    def __init__(self, file: GitHubFile | None):
        self.file = file
        self.pending: tuple[dict, str] | None = None
        self.cv = threading.Condition()
        if file:
            threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, state: dict, message: str) -> None:
        if not self.file:
            return
        with self.cv:
            self.pending = (state, message)
            self.cv.notify()

    def _loop(self) -> None:
        while True:
            with self.cv:
                while self.pending is None:
                    self.cv.wait()
                state, message = self.pending
                self.pending = None
            try:
                self.file.save(state, message)
            except Exception:  # keep serving; the next session retries with a newer snapshot
                log.exception("saving the shared run failed")
            time.sleep(2)


def load_run(file: GitHubFile | None, reference_path: Path) -> SharedRun:
    old = None
    if file:
        file.ensure_branch()
        old = file.load()
        if old and old.get("version") == 1 and old.get("scoring") == PANEL_ID:
            return SharedRun(old)
    run = SharedRun.from_reference(json.loads(reference_path.read_text(encoding="utf-8")))
    if old and old.get("version") == 1:
        # Scored under an older rule: restart the rows from the held-out reference, keep the
        # effort and history. (Device setups are not re-scored here: too slow on a small host.)
        run.migrated_from(old)
        message = f"Re-score the shared run on the held-out panel ({PANEL_ID})"
    else:
        message = "Start the shared run from the reference run (held-out scores)"
    if file:
        file.save(run.snapshot(), message)
    return run


class Checker:
    """Checks queued sessions one at a time in a background thread."""

    def __init__(self, get_run, saver: Saver):
        self.get_run, self.saver = get_run, saver
        self.jobs: dict[str, dict] = {}
        self.queue: list[str] = []
        self.cv = threading.Condition()
        self.counter = 0
        threading.Thread(target=self._loop, daemon=True).start()

    def submit(self, body: dict) -> dict:
        with self.cv:
            self.counter += 1
            jid = f"{int(time.time())}-{self.counter}"
            self.jobs[jid] = {"status": "queued", "body": body}
            self.queue.append(jid)
            for old in list(self.jobs)[:-KEEP_JOBS]:
                if old not in self.queue:
                    self.jobs.pop(old, None)
            self.cv.notify()
            return {"id": jid, "ahead": len(self.queue) - 1}

    def status(self, jid: str) -> dict | None:
        with self.cv:
            job = self.jobs.get(jid)
            if job is None:
                return None
            out = {k: v for k, v in job.items() if k != "body"}
            if job["status"] == "queued":
                out["ahead"] = self.queue.index(jid) if jid in self.queue else 0
            return out

    def _loop(self) -> None:
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                jid = self.queue[0]
                job = self.jobs[jid]
                job["status"] = "checking"
            try:
                b = job["body"]
                out = self.get_run().add_session(b["rows"], b["setups"], b["seconds"], b["plan"])
                st = out["state"]
                self.saver.submit(st, f"Session {st['shared']['rev']}: best {st['best']['fitness']:.3f} "
                                      f"({out['gained']:+.3f}), {len(out['verified'])} setups held out")
                result = {"status": "done", "gained": out["gained"], "verified": len(out["verified"]),
                          "state": st}
            except Exception as err:  # report, keep serving
                log.exception("checking a session failed")
                result = {"status": "failed", "error": str(err)[:200]}
            with self.cv:
                self.queue.pop(0)
                job.clear()
                job.update(result)


# ---------- web app ---------------------------------------------------------------------------

from fastapi import FastAPI, HTTPException, Request  # noqa: E402  (web extra)
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402


class PlanIn(BaseModel):
    by: str = ""
    rationale: str = ""
    focusText: str = ""  # noqa: N815  (matches the site's field name)


class SessionIn(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list, max_length=64)
    setups: int = 0
    seconds: float = 0.0
    plan: PlanIn = Field(default_factory=PlanIn)



def create_app(file: GitHubFile | None = None, reference_path: Path | None = None,
               allowed_origins: list[str] | None = None, min_interval_s: float = MIN_INTERVAL_S):
    app = FastAPI(title="onexx shared run")
    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins or [], allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])
    holder: dict[str, Any] = {}
    saver = Saver(file)
    last_post: dict[str, float] = {}
    loading = threading.Lock()

    def run() -> SharedRun:
        with loading:
            if "run" not in holder:
                holder["run"] = load_run(file, reference_path or default_reference())
        return holder["run"]

    checker = Checker(run, saver)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/run")
    def get_run() -> dict:
        return run().snapshot()

    @app.post("/run/session", status_code=202)
    def post_session(body: SessionIn, request: Request) -> dict:
        forwarded = request.headers.get("x-forwarded-for")
        who = (forwarded or (request.client.host if request.client else "?")).split(",")[0].strip()
        t = time.monotonic()
        if t - last_post.get(who, -1e9) < min_interval_s:
            raise HTTPException(429, "One session at a time, please.")
        last_post[who] = t
        run()  # load (or migrate) before queueing, so errors surface here
        return checker.submit({"rows": body.rows, "setups": body.setups, "seconds": body.seconds,
                               "plan": body.plan.model_dump()})

    @app.get("/run/session/{jid}")
    def session_status(jid: str) -> dict:
        out = checker.status(jid)
        if out is None:
            raise HTTPException(404, "Unknown session (the server may have restarted).")
        return out

    return app


def app_from_env():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    file = None
    if token:
        file = GitHubFile(token, os.environ.get("GITHUB_REPO", "Issimonmutunga/storagexx"),
                          os.environ.get("SHARED_BRANCH", "shared-run"),
                          os.environ.get("SHARED_PATH", "shared/run.json"))
    else:
        log.warning("GITHUB_TOKEN not set: the shared run lives in memory only")
    origins = os.environ.get("ALLOWED_ORIGINS",
                             "https://issimonmutunga.github.io,http://localhost:8001,http://127.0.0.1:8001")
    ref = os.environ.get("REFERENCE_PATH")
    return create_app(file, Path(ref) if ref else None, [o.strip() for o in origins.split(",") if o.strip()])


app = app_from_env()  # the shared run itself loads on the first request
