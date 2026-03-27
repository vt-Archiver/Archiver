from __future__ import annotations

from pathlib import Path

from archiver_core.operations import append_error_record, append_run_record
from archiver_website_core.operator_console import create_operator_app


def test_operator_console_queue_and_state(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ARCHIVER_OPERATOR_KEY", "test-key-safe-1234")
    persons_root = tmp_path / "persons"
    app = create_operator_app("MichiMochievee", persons_root=persons_root)
    app.config["TESTING"] = True
    client = app.test_client()
    # Authenticate the test session
    with client.session_transaction() as sess:
        sess["operator_authenticated"] = True
    context = app.config["STREAMER_CONTEXT"]

    append_run_record(context, {"run_id": "run-1", "job_type": "twitch_vod_ingest", "status": "complete"})
    append_error_record(context, {"run_id": "run-1", "job_type": "twitch_vod_ingest", "error": "boom", "at": "2026-03-19T00:00:00Z"})

    create_response = client.post(
        "/api/queue",
        json={"job_type": "twitch_vod_ingest", "payload": {"vod_id": "123"}},
    )
    assert create_response.status_code == 201
    job = create_response.get_json()

    state_response = client.get("/api/state")
    assert state_response.status_code == 200
    payload = state_response.get_json()
    assert any(item["job_id"] == job["job_id"] for item in payload["queue"])
    assert payload["runs"][0]["run_id"] == "run-1"
    assert payload["errors"][0]["error"] == "boom"

    move_response = client.post(f"/api/queue/{job['job_id']}/move", json={"index": 0})
    assert move_response.status_code == 200

    monkeypatch.setattr(
        "archiver_website_core.operator_console.dispatch_queue_job",
        lambda context, item: {"run_id": "run-2", "job_id": item["job_id"], "status": "complete"},
    )
    run_response = client.post(f"/api/queue/{job['job_id']}/run")
    assert run_response.status_code == 200
    assert run_response.get_json()["run_id"] == "run-2"

    delete_response = client.delete(f"/api/queue/{job['job_id']}")
    assert delete_response.status_code == 200
    assert delete_response.get_json()["removed"] is True


def test_operator_console_live_monitor_controls(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ARCHIVER_OPERATOR_KEY", "test-key-safe-1234")
    persons_root = tmp_path / "persons"
    app = create_operator_app("MichiMochievee", persons_root=persons_root)
    app.config["TESTING"] = True
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["operator_authenticated"] = True

    start_response = client.post("/api/live-monitor/start", json={"channels": ["michimochievee"]})
    assert start_response.status_code == 200
    assert start_response.get_json()["enabled"] is True

    monkeypatch.setattr(
        "archiver_website_core.operator_console.reconcile_live_sessions",
        lambda streamer, channels, persons_root=None, client_id=None, access_token=None: {
            "started": ["123"],
            "finalized": [],
            "active_ids": ["123"],
        },
    )
    reconcile_response = client.post("/api/live-monitor/reconcile", json={"channels": ["michimochievee"]})
    assert reconcile_response.status_code == 200
    assert reconcile_response.get_json()["started"] == ["123"]

    stop_response = client.post("/api/live-monitor/stop", json={})
    assert stop_response.status_code == 200
    assert stop_response.get_json()["enabled"] is False
