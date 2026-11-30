"""Regressions from the independent operational integration review."""

import json
import threading
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from disinforadar import api, models, sources
from disinforadar.contracts import PostEvent, Signal


@pytest.fixture(autouse=True)
def isolated_operations(monkeypatch):
    monkeypatch.setattr(api.PeriodicMonitor, "start", lambda self: None)
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", None)
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def finished_job(client, job_id):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] not in {"queued", "running"}:
            return job
        threading.Event().wait(0.005)
    pytest.fail("Background job did not finish")


def raw_record(identifier="1", **changes):
    return {
        "post_id": identifier,
        "account_id": "author-" + identifier,
        "source": "fixture",
        "text": "A captured preparedness notice for analysts.",
        "created_at": "2026-01-01T10:00:00Z",
        "language": "en",
        **changes,
    }


def test_paused_monitor_does_not_capture_after_waiting_for_another_write(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(api.PeriodicMonitor, "start", lambda self: None)
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", None)
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    application = api.create_app(tmp_path / "monitor-lock.sqlite3")
    captured = []
    waiting_for_write = threading.Event()
    original_lock = application.state.store.lock

    class ObservedLock:
        def __enter__(self):
            if threading.current_thread().name.startswith("disinforadar-job"):
                waiting_for_write.set()
            original_lock.acquire()
            return self

        def __exit__(self, *args):
            original_lock.release()

    def source(tag, state, observed):
        captured.append(tag)
        return [], {**state, "status": "connected_no_matches"}

    monkeypatch.setattr(api, "fetch_hashtag", source)
    application.state.store.lock = ObservedLock()
    with TestClient(application) as client:
        run_id = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()["id"]
        route = f"/api/runs/{run_id}/monitor"
        assert client.post(route, json={"enabled": True}).status_code == 200
        # Model a write/import already in progress. The monitor worker has started
        # but cannot enter the capture's atomic storage section until it finishes.
        with application.state.store.lock:
            application.state.monitor.run_once(now=0)
            assert waiting_for_write.wait(timeout=2)
            job = client.get("/api/jobs").json()[0]
            assert job["status"] == "running"
            paused = client.post(route, json={"enabled": False})
            assert paused.status_code == 200, paused.text
            assert not paused.json()["enabled"]
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{job['id']}").json()
            if job["status"] not in {"queued", "running"}:
                break
            threading.Event().wait(0.005)
        assert job["status"] == "succeeded", job
        assert captured == [], (
            "A paused monitoring task fetched after waiting for storage"
        )
        assert job["result"].get("skipped")


@pytest.mark.parametrize("previous", [None, False, True])
def test_server_lifespan_restores_prior_model_override(tmp_path, monkeypatch, previous):
    monkeypatch.setenv("DISINFORADAR_ENABLE_MODELS", "1")
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", previous)
    application = api.create_app(tmp_path / "model-scope.sqlite3")
    application.state.store.save_settings({"text_models_enabled": False})
    # Reconstruct so the server reads the durable preference before startup.
    application = api.create_app(application.state.store.path)
    with TestClient(application) as client:
        assert client.get("/api/health").json()["models_enabled"] is False
        assert (
            client.post("/api/settings", json={"text_models_enabled": True}).json()[
                "text_models"
            ]["enabled"]
            is True
        )
    assert models._ENABLED_OVERRIDE is previous
    assert models.models_enabled() is (True if previous is None else previous)


def test_renaming_archived_run_does_not_restore_or_restart_monitoring(tmp_path):
    with TestClient(api.create_app(tmp_path / "archived.sqlite3")) as client:
        run_id = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()["id"]
        client.post(f"/api/runs/{run_id}/monitor", json={"enabled": True})
        client.patch(f"/api/runs/{run_id}", json={"name": "Archived", "archived": True})
        renamed = client.patch(
            f"/api/runs/{run_id}", json={"name": "Renamed archived capture"}
        )
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["archived"] is True
        assert renamed.json()["monitor"]["enabled"] is False
        assert client.get("/api/runs").json() == []
        assert (
            client.get("/api/runs?archived=true")
            .json()[0]["name"]
            .startswith("Renamed")
        )


@pytest.mark.parametrize("receipt_delta", [12, -5])
def test_source_availability_uses_response_receipt_without_clock_regression(
    monkeypatch, receipt_delta
):
    start = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
    receipt = start + timedelta(seconds=receipt_delta)
    monkeypatch.setattr(sources, "utc_now", lambda: receipt)
    provider_status = {
        "id": "11",
        "uri": "https://social.example/status/11",
        "created_at": (start - timedelta(seconds=5)).isoformat(),
        "visibility": "public",
        "reblog": None,
        "content": "<p>A public captured observation.</p>",
        "account": {"id": "author-11", "url": "https://social.example/@author"},
    }
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json=[provider_status])
        )
    ) as client:
        posts, state = sources.fetch_hashtag("climate", {}, start, client)
    expected = max(start, receipt)
    assert len(posts) == 1 and posts[0].observed_at == expected
    assert posts[0].account_metadata["snapshot_observed_at"] == expected.isoformat()
    assert state["last_success_at"] == state["last_received_at"] == expected.isoformat()


def test_poll_snapshot_and_cooldown_start_at_response_receipt(tmp_path, monkeypatch):
    start = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
    receipt = start + timedelta(seconds=12)
    clock = [start]
    monkeypatch.setattr(api, "utc_now", lambda: clock[0])

    def source(tag, state, observed):
        post = PostEvent.model_validate(
            raw_record("receipt", observed_at=receipt.isoformat())
        )
        return [post], {**state, "last_success_at": receipt.isoformat(), "cursor": "11"}

    monkeypatch.setattr(api, "fetch_hashtag", source)
    with TestClient(api.create_app(tmp_path / "receipt.sqlite3")) as client:
        run_id = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()["id"]
        response = client.post(f"/api/runs/{run_id}/poll")
        assert response.status_code == 200, response.text
        captured = response.json()
        assert captured["cutoff"] == receipt.isoformat()
        assert captured["visible_posts"] == 1
        assert (
            captured["run"]["source_state"]["next_poll_at"]
            == (receipt + timedelta(seconds=30)).isoformat()
        )
        clock[0] = start + timedelta(seconds=31)
        assert client.post(f"/api/runs/{run_id}/poll").status_code == 429


def test_capture_capacity_pauses_monitor_without_advancing_source_cursor(
    tmp_path, monkeypatch
):
    application = api.create_app(tmp_path / "capacity.sqlite3")

    def source(tag, state, observed):
        post = PostEvent.model_validate(raw_record(observed_at=observed.isoformat()))
        return [post], {**state, "cursor": "new-cursor"}

    monkeypatch.setattr(api, "fetch_hashtag", source)
    with TestClient(application) as client:
        run = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()
        run_id = run["id"]
        application.state.store.source_state(
            run_id, {**run["source_state"], "cursor": "old-cursor"}
        )
        client.post(f"/api/runs/{run_id}/monitor", json={"enabled": True})
        original_get_run = application.state.store.get_run

        def full_run(identifier):
            result = original_get_run(identifier)
            if result and identifier == run_id:
                result["post_count"] = 5000
            return result

        monkeypatch.setattr(application.state.store, "get_run", full_run)
        response = client.post(f"/api/runs/{run_id}/poll")
        assert response.status_code == 422, response.text
        stored = client.get(f"/api/runs/{run_id}").json()
        assert stored["source_state"]["status"] == "capture_paused"
        assert "5,000" in stored["source_state"]["error"]
        assert stored["source_state"]["cursor"] == "old-cursor"
        assert stored["monitor"]["enabled"] is False
        assert application.state.store.enabled_monitors() == []
        assert application.state.store.count_observations(run_id) == 0


def test_background_import_deduplicates_active_file_and_persists_progress(
    tmp_path, monkeypatch
):
    entered, release = threading.Event(), threading.Event()
    normal_score = api.score_post

    def blocked_score(post):
        entered.set()
        assert release.wait(timeout=3)
        return normal_score(post)

    monkeypatch.setattr(api, "score_post", blocked_score)
    with TestClient(api.create_app(tmp_path / "background-import.sqlite3")) as client:
        run_id = client.post("/api/runs", json={"mode": "replay"}).json()["id"]
        payload = json.dumps([raw_record("1"), raw_record("2")])
        route = f"/api/runs/{run_id}/import?background=true"
        response = client.post(route, content=payload)
        assert response.status_code == 202, response.text
        job_id = response.json()["id"]
        try:
            assert entered.wait(timeout=2)
            duplicate = client.post(route, content=payload)
            assert duplicate.status_code == 202 and duplicate.json()["id"] == job_id
        finally:
            release.set()
        job = finished_job(client, job_id)
        assert job["status"] == "succeeded", job
        assert job["result"]["inserted"] == 2
        assert job["progress"]["completed"] == job["progress"]["total"] == 2
        records = client.get(f"/api/runs/{run_id}/observations").json()
        assert records["total"] == 2 and all(r["input_hash"] for r in records["items"])
        repeated = client.post(route, content=payload)
        assert finished_job(client, repeated.json()["id"])["result"]["inserted"] == 0
        invalid = client.post(route, json=[raw_record("synthetic", is_demo=True)])
        assert invalid.status_code == 202
        failure = finished_job(client, invalid.json()["id"])
        assert failure["status"] == "failed"
        assert "Synthetic observations belong only in demo" in failure["error"]
        assert client.get(f"/api/runs/{run_id}/observations").json()["total"] == 2


def test_rescore_reports_total_model_failure_and_keeps_failure_provenance(
    tmp_path, monkeypatch
):
    with TestClient(api.create_app(tmp_path / "failed-models.sqlite3")) as client:
        run_id = client.post("/api/runs", json={"mode": "replay"}).json()["id"]
        assert (
            client.post(f"/api/runs/{run_id}/import", json=[raw_record()]).status_code
            == 200
        )
        client.post("/api/settings", json={"text_models_enabled": True})
        monkeypatch.setattr(
            api,
            "model_status",
            lambda: {"dependencies": {"torch": True, "transformers": True}},
        )

        def failed_score(post):
            return models.serialize_signals(
                {
                    "fake": Signal(status="failed", reason="Checkpoint unavailable"),
                    "emotion": Signal(status="failed", reason="Checkpoint unavailable"),
                    "bot": Signal(status="unavailable", reason="No platform model"),
                },
                post,
            )

        monkeypatch.setattr(api, "score_post", failed_score)
        queued = client.post(f"/api/runs/{run_id}/rescore")
        assert queued.status_code == 202, queued.text
        job = finished_job(client, queued.json()["id"])
        assert job["status"] == "failed"
        assert "failed for every observation" in job["error"]
        assert job["result"] is None
        record = client.get(f"/api/runs/{run_id}/observations").json()["items"][0]
        assert record["signals"]["fake"]["status"] == "failed"
        assert record["signals"]["emotion"]["status"] == "failed"
        assert record["input_hash"] and record["signals"]["fake"]["input_sha256"]
