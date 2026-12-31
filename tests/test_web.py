import pytest
from fastapi.testclient import TestClient

from storagexx.web.app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "d.sqlite", autostart=False)
    trainer = app.state.trainer
    # Keep tests fast: small evaluation budget for the default run.
    trainer.new_run(
        trainer.search.env.__class__(n_trials=8), trainer.search.weights, "test"
    )
    trainer.search.pop_size = trainer.search.n_children = 4
    with TestClient(app) as c:
        c.trainer = trainer
        yield c


def test_index_and_static(client):
    r = client.get("/")
    assert r.status_code == 200 and "storagexx Discovery" in r.text
    assert client.get("/static/app.js").status_code == 200


def test_status_before_training(client):
    s = client.get("/api/status").json()
    assert s["running"] is False and s["generation"] == 0 and s["best"] is None
    assert client.get("/api/feasibility").json()["criteria"] == []


def test_data_endpoints_after_steps(client):
    for _ in range(2):
        client.trainer.step_once()
    s = client.get("/api/status").json()
    assert s["generation"] == 2 and s["evaluations"] >= 4 and s["best"] is not None
    assert len(client.get("/api/generations").json()) == 2
    assert client.get("/api/pareto").json()
    assert client.get("/api/evaluations?order=recent&limit=3").json()
    feas = client.get("/api/feasibility").json()
    assert {c["key"] for c in feas["criteria"]} >= {"precision", "drift", "attribution"}
    csv = client.get("/api/export.csv")
    assert csv.status_code == 200 and csv.text.startswith("id,run_id,generation")
    assert "evaluations" in client.get("/api/export.json").json()


def test_trainer_start_stop(client):
    from storagexx.web.app import wait_for_generations

    assert client.post("/api/trainer/start").json()["running"] is True
    wait_for_generations(client.trainer, 1, timeout=60)
    assert client.post("/api/trainer/stop").json()["running"] is False
    assert client.get("/api/status").json()["running"] is False


def test_new_run_validation(client):
    body = {"environment": {"noise_std": 0.01, "n_trials": 8}, "note": "lab"}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    rid = r.json()["run_id"]
    status = client.get("/api/status").json()
    assert status["run"]["id"] == rid and status["run"]["environment"]["noise_std"] == 0.01
    assert client.post("/api/runs", json={"environment": {"bogus": 1}}).status_code == 422
    assert client.get("/api/generations?run_id=9999").status_code == 404


def test_new_run_accepts_resonances(client):
    r = client.post("/api/runs", json={
        "environment": {"resonances": [[120, 15, 3], [200, 20, 4]], "res_shift": 5,
                        "res_width_drift": 0.1, "n_trials": 8},
        "weights": {},
    })
    assert r.status_code == 200, r.text
    runs = client.get("/api/runs").json()
    env = runs[0]["environment"] if isinstance(runs, list) else runs["runs"][0]["environment"]
    assert env["resonances"] == [[120.0, 15.0, 3.0], [200.0, 20.0, 4.0]]
    bad = client.post("/api/runs", json={"environment": {"resonances": [[1, 2]]}, "weights": {}})
    assert bad.status_code == 422
