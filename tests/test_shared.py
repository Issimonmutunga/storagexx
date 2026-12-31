"""Shared run server: verification on the held-out panel, merging, queueing and migration."""

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from storagexx.discovery.validate import PANEL_ID
from storagexx.shared import SharedRun, create_app, merge_rows

REF = Path(__file__).resolve().parents[1] / "site" / "data" / "reference.json"
GENES = ("f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive")


def small_reference(n=4):
    ref = json.loads(REF.read_text(encoding="utf-8"))
    ref["top"] = ref["top"][:n]
    return ref


def test_reference_starts_from_held_out_scores():
    ref = small_reference()
    run = SharedRun.from_reference(ref)
    assert run.state["scoring"] == PANEL_ID
    held = {round(r["held_out"]["fitness"], 9) for r in ref["top"]}
    assert all(round(r["fitness"], 9) in held for r in run.state["rows"])
    assert run.state["best"]["fitness"] == max(r["fitness"] for r in run.state["rows"])


def test_session_scores_are_held_out_not_claimed():
    run = SharedRun.from_reference(small_reference())
    genes = {k: run.state["rows"][0][k] for k in GENES}
    fake = {**genes, "f1": genes["f1"] + 1, "fitness": 99.0, "drift_bits": 60.0}
    out = run.add_session([fake, {"nonsense": True}], setups=10**9, seconds=1e9,
                          plan={"by": "x" * 500, "rationale": "a\nb"})
    assert 1 <= len(out["verified"]) <= 3
    assert all(r["fitness"] < 20 for r in out["verified"])  # the claimed 99 was ignored
    s = out["state"]
    assert s["totals"]["sessions"] == 1
    assert s["totals"]["setups"] <= 5000 and s["totals"]["seconds"] <= 900
    assert len(s["plans"][-1]["by"]) <= 48 and "\n" not in s["plans"][-1]["rationale"]
    assert s["shared"]["rev"] == 1


def test_migration_keeps_effort_and_rescores_rows():
    old = SharedRun.from_reference(small_reference()).snapshot()
    old.pop("scoring")
    old["rows"][0]["fitness"] = 50.0  # scored under an older rule
    old["totals"] = {"sessions": 7, "setups": 900, "seconds": 120.0}
    old["shared"]["rev"] = 7
    run = SharedRun.from_reference(small_reference()).migrated_from(old)
    assert run.state["totals"]["sessions"] == 7 and run.state["shared"]["rev"] == 8
    assert run.state["best"]["fitness"] < 20


def test_merge_keeps_best_distinct_and_drops_failed_controls():
    a = {"f1": 50, "f2": 70, "duration": 1.0, "drive": 2.0, "adc_bits": 12, "use_reference": 0,
         "fr1": 47, "fr2": 59, "ref_drive": 1.0, "fitness": 5.0, "null_control_ok": 1}
    rows = merge_rows([a], [{**a, "fitness": 6.0}, {**a, "f1": 51, "fitness": 9.0, "null_control_ok": 0}])
    assert [r["fitness"] for r in rows] == [6.0]


def test_api_queues_checks_and_rate_limits(tmp_path):
    ref_path = tmp_path / "ref.json"
    ref_path.write_text(json.dumps(small_reference(3)), encoding="utf-8")
    client = TestClient(create_app(None, ref_path, ["http://localhost:8001"], min_interval_s=60))
    state = client.get("/run").json()
    assert state["version"] == 1 and state["rows"]
    r = client.post("/run/session", json={"rows": [state["rows"][0]], "setups": 12, "seconds": 30,
                                          "plan": {"by": "test", "rationale": "hi"}})
    assert r.status_code == 202
    jid = r.json()["id"]
    for _ in range(300):
        st = client.get(f"/run/session/{jid}").json()
        if st["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert st["status"] == "done" and st["state"]["totals"]["sessions"] == 1
    assert client.post("/run/session", json={"rows": []}).status_code == 429
    assert client.get("/run/session/nope").status_code == 404
    pre = client.options("/run", headers={"Origin": "http://localhost:8001",
                                          "Access-Control-Request-Method": "GET"})
    assert pre.headers.get("access-control-allow-origin") == "http://localhost:8001"
