"""Shared run server: verification, merging, rate limiting and persistence."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from storagexx.shared import SharedRun, create_app, merge_rows

REF = Path(__file__).resolve().parents[1] / "site" / "data" / "reference.json"


def small_reference(n=4):
    ref = json.loads(REF.read_text(encoding="utf-8"))
    ref["top"] = ref["top"][:n]
    return ref


def test_reference_is_rescored_with_this_code():
    ref = small_reference()
    run = SharedRun.from_reference(ref)
    best = run.state["best"]
    assert best["fitness"] == max(r["fitness"] for r in run.state["rows"])
    # Scores are recomputed here, not copied from the file.
    assert all("fitness" in r and r["null_control_ok"] for r in run.state["rows"])


def test_session_scores_are_computed_server_side_not_trusted():
    run = SharedRun.from_reference(small_reference())
    genes = {k: run.state["rows"][0][k] for k in
             ("f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive")}
    fake = {**genes, "f1": genes["f1"] + 1, "fitness": 99.0, "drift_bits": 60.0}
    out = run.add_session([fake, {"nonsense": True}], setups=10**9, seconds=1e9,
                          plan={"by": "x" * 500, "rationale": "a\nb"})
    assert all(r["fitness"] < 20 for r in out["verified"])  # the claimed 99 was ignored
    s = out["state"]
    assert s["totals"]["sessions"] == 1
    assert s["totals"]["setups"] <= 5000 and s["totals"]["seconds"] <= 900
    assert len(s["plans"][-1]["by"]) <= 48 and "\n" not in s["plans"][-1]["rationale"]
    assert s["shared"]["rev"] == 1


def test_merge_keeps_best_distinct_and_drops_failed_controls():
    a = {"f1": 50, "f2": 70, "duration": 1.0, "drive": 2.0, "adc_bits": 12, "use_reference": 0,
         "fr1": 47, "fr2": 59, "ref_drive": 1.0, "fitness": 5.0, "null_control_ok": 1}
    rows = merge_rows([a], [{**a, "fitness": 6.0}, {**a, "f1": 51, "fitness": 9.0, "null_control_ok": 0}])
    assert [r["fitness"] for r in rows] == [6.0]


def test_api_round_trip_and_rate_limit(tmp_path):
    ref_path = tmp_path / "ref.json"
    ref_path.write_text(json.dumps(small_reference(3)), encoding="utf-8")
    client = TestClient(create_app(None, ref_path, ["http://localhost:8001"], min_interval_s=60))
    state = client.get("/run").json()
    assert state["version"] == 1 and state["rows"]
    row = state["rows"][0]
    r = client.post("/run/session", json={"rows": [row], "setups": 12, "seconds": 30,
                                          "plan": {"by": "test", "rationale": "hi"}})
    assert r.status_code == 200 and r.json()["state"]["totals"]["sessions"] == 1
    assert client.post("/run/session", json={"rows": []}).status_code == 429
    pre = client.options("/run", headers={"Origin": "http://localhost:8001",
                                          "Access-Control-Request-Method": "GET"})
    assert pre.headers.get("access-control-allow-origin") == "http://localhost:8001"
