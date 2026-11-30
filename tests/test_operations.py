"""Exercise configured product workflows through the local API without external I/O."""

import copy
import json
import threading
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from disinforadar import api, models
from disinforadar.contracts import PostEvent, utc_now

SECRET = "sk-fixture-credential-never-a-real-key-123456789"


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", None)
    # Scheduling is advanced explicitly, so tests never wait for the wall clock.
    monkeypatch.setattr(api.PeriodicMonitor, "start", lambda self: None)
    monkeypatch.setattr(
        api,
        "fetch_hashtag",
        lambda *args: pytest.fail("A test attempted an external source call"),
    )
    monkeypatch.setattr(
        api,
        "investigate_brief",
        lambda *args, **kwargs: pytest.fail("A test attempted external AI inference"),
    )


def wait_job(client, job_id):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        response = client.get(f"/api/jobs/{job_id}")
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] not in {"queued", "running"}:
            return job
        time.sleep(0.01)
    pytest.fail(f"Background job {job_id} did not complete")


def walkthrough_brief(client):
    snapshot = client.post("/api/demo").json()
    run_id = snapshot["run"]["id"]
    response = client.post(
        f"/api/runs/{run_id}/campaigns/{snapshot['campaigns'][0]['id']}/briefs",
        json={"cutoff": snapshot["cutoff"]},
    )
    assert response.status_code == 201, response.text
    return run_id, response.json()["brief"]


def test_settings_preserve_preferences_but_never_persist_or_return_keys(tmp_path):
    path = tmp_path / "operations.sqlite3"
    app = api.create_app(path)
    with TestClient(app) as client:
        response = client.post(
            "/api/settings",
            json={
                "api_key": SECRET,
                "ai_model": "gpt-5-mini",
                "ai_language": "ar",
                "text_models_enabled": False,
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["ai"] == {
            "provider": "openai",
            "provider_name": "OpenAI",
            "default_models": {
                "openai": "gpt-5-mini",
                "gemini": "gemini-3-flash-preview",
            },
            "model": "gpt-5-mini",
            "language": "ar",
            "configured": True,
            "credential_source": "session",
        }
        run_id = client.post("/api/demo").json()["run"]["id"]
        for route in (
            "/api/settings",
            "/api/health",
            "/api/jobs",
            f"/api/runs/{run_id}/export",
        ):
            assert SECRET not in client.get(route).text
        durable = app.state.store.settings()
        assert durable == {
            "ai_model": "gpt-5-mini",
            "ai_language": "ar",
            "text_models_enabled": False,
        }
        assert SECRET not in json.dumps(durable)
    with TestClient(api.create_app(path)) as client:
        settings = client.get("/api/settings").json()
        assert settings["ai"]["language"] == "ar"
        assert settings["ai"]["configured"] is False
        assert settings["ai"]["credential_source"] == "none"
    assert all(SECRET.encode() not in file.read_bytes() for file in tmp_path.iterdir())


@pytest.mark.parametrize("bad_key", ["short-secret", SECRET + " space", SECRET * 20])
def test_invalid_credentials_are_not_echoed_in_validation_errors(tmp_path, bad_key):
    with TestClient(api.create_app(tmp_path / "settings.sqlite3")) as client:
        response = client.post("/api/settings", json={"api_key": bad_key})
        assert response.status_code == 422, response.text
        assert bad_key not in response.text
        assert client.get("/api/settings").json()["ai"]["configured"] is False


def test_session_key_can_be_cleared_and_environment_key_stays_private(
    tmp_path, monkeypatch
):
    environment_key = SECRET + "-environment"
    monkeypatch.setenv("OPENAI_API_KEY", environment_key)
    with TestClient(api.create_app(tmp_path / "settings.sqlite3")) as client:
        settings = client.get("/api/settings")
        assert settings.json()["ai"]["credential_source"] == "environment"
        assert environment_key not in settings.text
        assert (
            client.post("/api/settings", json={"api_key": SECRET}).json()["ai"][
                "credential_source"
            ]
            == "session"
        )
        cleared = client.post("/api/settings", json={"clear_api_key": True})
        assert cleared.json()["ai"]["credential_source"] == "environment"
        monkeypatch.delenv("OPENAI_API_KEY")
        assert client.get("/api/settings").json()["ai"]["configured"] is False


def test_monitor_survives_restart_and_archiving_pauses_until_reenabled(
    tmp_path, monkeypatch
):
    path = tmp_path / "monitor.sqlite3"
    captured = []
    now = utc_now()

    def source(tag, state, observed):
        captured.append(tag)
        post = PostEvent(
            post_id="capture-1",
            account_id="source-account",
            source="mastodon",
            text="A captured source observation",
            created_at=now - timedelta(seconds=10),
            observed_at=observed,
            language="en",
        )
        return [post], {**state, "status": "connected", "cursor": "capture-1"}

    monkeypatch.setattr(api, "fetch_hashtag", source)
    with TestClient(api.create_app(path)) as client:
        run_id = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()["id"]
        response = client.post(
            f"/api/runs/{run_id}/monitor",
            json={"enabled": True, "interval_seconds": 90},
        )
        assert response.status_code == 200, response.text
        assert response.json() == {"enabled": True, "interval_seconds": 90}
    restarted = api.create_app(path)
    with TestClient(restarted) as client:
        assert client.get(f"/api/runs/{run_id}").json()["monitor"]["enabled"]
        restarted.state.monitor.run_once(now=0)
        jobs = client.get("/api/jobs", params={"run_id": run_id}).json()
        assert len(jobs) == 1 and jobs[0]["kind"] == "poll"
        assert wait_job(client, jobs[0]["id"])["status"] == "succeeded"
        assert captured == ["climate"]
        assert client.get(f"/api/runs/{run_id}").json()["post_count"] == 1
        archived = client.patch(
            f"/api/runs/{run_id}", json={"name": "Archived capture", "archived": True}
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["monitor"]["enabled"] is False
        assert restarted.state.store.enabled_monitors() == []
        restarted.state.monitor.run_once(now=100)
        assert len(client.get("/api/jobs").json()) == 1
        assert client.get("/api/runs").json() == []
        assert (
            client.get("/api/runs", params={"archived": True}).json()[0]["id"] == run_id
        )
        assert (
            client.post(
                f"/api/runs/{run_id}/monitor", json={"enabled": True}
            ).status_code
            == 422
        )
        restored = client.patch(
            f"/api/runs/{run_id}", json={"name": "Restored capture", "archived": False}
        ).json()
        assert restored["archived"] is False
        assert restored["monitor"] == {"enabled": False, "interval_seconds": 90}
        assert client.get("/api/runs").json()[0]["name"] == "Restored capture"


def test_monitor_rejects_replay_and_invalid_intervals(tmp_path):
    with TestClient(api.create_app(tmp_path / "monitor.sqlite3")) as client:
        replay = client.post("/api/runs", json={"mode": "replay"}).json()["id"]
        assert (
            client.post(
                f"/api/runs/{replay}/monitor", json={"enabled": True}
            ).status_code
            == 422
        )
        live = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()["id"]
        for interval in (0, 29, 3601):
            assert (
                client.post(
                    f"/api/runs/{live}/monitor",
                    json={"enabled": True, "interval_seconds": interval},
                ).status_code
                == 422
            )


def test_rename_and_search_honor_cutoff_and_use_literal_search(tmp_path):
    with TestClient(api.create_app(tmp_path / "search.sqlite3")) as client:
        run_id = client.post("/api/runs", json={"mode": "replay"}).json()["id"]
        records = [
            {
                "post_id": "early",
                "account_id": "a",
                "source": "fixture",
                "text": "Alpha preparedness notice",
                "created_at": "2026-01-01T10:00:00Z",
                "observed_at": "2026-01-01T10:00:00Z",
            },
            {
                "post_id": "late-observation",
                "account_id": "b",
                "source": "fixture",
                "text": "alpha delayed notice",
                "created_at": "2026-01-01T10:00:10Z",
                "observed_at": "2026-01-01T10:01:00Z",
            },
            {
                "post_id": "author-match",
                "account_id": "ALPHA-author",
                "source": "fixture",
                "text": "A different post",
                "created_at": "2026-01-01T10:00:20Z",
            },
        ]
        assert (
            client.post(f"/api/runs/{run_id}/import", json=records).status_code == 200
        )
        renamed = client.patch(
            f"/api/runs/{run_id}", json={"name": "  Analyst workspace  "}
        )
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["name"] == "Analyst workspace"
        assert (
            client.patch(f"/api/runs/{run_id}", json={"name": " "}).status_code == 422
        )
        route = f"/api/runs/{run_id}/observations"
        assert client.get(route, params={"search": "AlPhA"}).json()["total"] == 3
        early = client.get(
            route, params={"search": "alpha", "cutoff": "2026-01-01T10:00:30Z"}
        ).json()
        assert early["total"] == 2 and early["stored_total"] == 3
        assert {item["post"]["post_id"] for item in early["items"]} == {
            "early",
            "author-match",
        }
        assert client.get(route, params={"search": "' OR 1=1 --"}).json()["total"] == 0
        assert client.get(route, params={"search": "%"}).json()["total"] == 0
        assert (
            client.get(route, params={"cutoff": "2026-01-01T10:00:30"}).status_code
            == 422
        )


def test_rescore_job_replaces_predictions_preserving_observations_and_briefs(
    tmp_path, monkeypatch
):
    with TestClient(api.create_app(tmp_path / "scoring.sqlite3")) as client:
        run_id, base = walkthrough_brief(client)
        route = f"/api/runs/{run_id}/rescore"
        before = client.get(f"/api/runs/{run_id}/observations").json()["items"]
        assert client.post(route).status_code == 409
        client.post("/api/settings", json={"text_models_enabled": True})
        monkeypatch.setattr(
            api, "model_status", lambda: {"dependencies": {"transformers": False}}
        )
        assert client.post(route).status_code == 409
        monkeypatch.setattr(
            api,
            "model_status",
            lambda: {
                "enabled": True,
                "dependencies": {"transformers": True, "torch": True},
            },
        )
        entered, release = threading.Event(), threading.Event()
        scored = []

        def score(post):
            entered.set()
            assert release.wait(timeout=3)
            scored.append(post.identity)
            result = models.serialize_signals(
                {
                    "fake": models.Signal(status="available", score=0.25),
                    "emotion": models.Signal(status="available", score=0.4),
                    "bot": models.Signal(
                        status="unavailable", reason="No account model"
                    ),
                },
                post,
            )
            return result

        monkeypatch.setattr(api, "score_post", score)
        response = client.post(route)
        assert response.status_code == 202, response.text
        job_id = response.json()["id"]
        try:
            assert entered.wait(timeout=2)
            assert client.post(route).json()["id"] == job_id
            assert client.post("/api/models/retry").status_code == 409
        finally:
            release.set()
        job = wait_job(client, job_id)
        assert job["status"] == "succeeded", job
        assert job["result"]["scored"] == job["result"]["available"] == 8
        assert job["progress"]["completed"] == job["progress"]["total"] == 8
        assert len(scored) == len(set(scored)) == 8
        after = client.get(f"/api/runs/{run_id}/observations").json()["items"]
        assert [item["post"] for item in after] == [item["post"] for item in before]
        assert [item["input_hash"] for item in after] == [
            item["input_hash"] for item in before
        ]
        assert all(item["signals"]["fake"]["score"] == 0.25 for item in after)
        assert all(item["signals"]["bot"]["score"] is None for item in after)
        assert client.get(f"/api/briefs/{base['id']}").json()["brief"] == base
        snapshot = client.get(f"/api/runs/{run_id}/snapshot").json()
        assert (
            snapshot["campaigns"][0]["assessment"]["status"] == "insufficient_evidence"
        )
        assert client.get("/api/jobs", params={"run_id": "different-run"}).json() == []
        assert client.get("/api/jobs/missing").status_code == 404


def test_ai_job_saves_new_brief_and_keeps_original_immutable(tmp_path, monkeypatch):
    with TestClient(api.create_app(tmp_path / "ai.sqlite3")) as client:
        run_id, base = walkthrough_brief(client)
        route = f"/api/briefs/{base['id']}/analyze"
        assert client.post(route).status_code == 409
        assert client.get("/api/jobs").json() == []
        client.post("/api/settings", json={"api_key": SECRET, "ai_language": "ar"})
        entered, release = threading.Event(), threading.Event()
        calls = []

        def analyze(original, *, api_key, model, language, provider):
            assert provider == "openai"
            calls.append((original["id"], api_key, model, language))
            entered.set()
            assert release.wait(timeout=3)
            enriched = copy.deepcopy(original)
            enriched.update(
                id="a" * 32,
                workflow_mode="openai_evidence_analysis",
                workflow_version="openai-evidence-v1",
                conclusion="Fixture analysis with references for human review",
            )
            enriched["provenance"]["cloud_analysis"] = {"base_brief_id": original["id"]}
            return enriched

        monkeypatch.setattr(api, "investigate_brief", analyze)
        response = client.post(route)
        assert response.status_code == 202, response.text
        job_id = response.json()["id"]
        try:
            assert entered.wait(timeout=2)
            assert client.post(route).json()["id"] == job_id
        finally:
            release.set()
        job = wait_job(client, job_id)
        assert job["status"] == "succeeded", job
        assert job["result"] == {"brief_id": "a" * 32, "base_brief_id": base["id"]}
        assert calls == [(base["id"], SECRET, "gpt-5-mini", "ar")]
        assert client.get(f"/api/briefs/{base['id']}").json()["brief"] == base
        summaries = client.get(f"/api/runs/{run_id}/briefs").json()
        assert len(summaries) == 2
        assert {item["workflow_mode"] for item in summaries} == {
            "deterministic_rules",
            "openai_evidence_analysis",
        }
        assert client.post(f"/api/briefs/{'a' * 32}/analyze").status_code == 409
        assert SECRET not in client.get("/api/jobs").text
        assert SECRET not in client.get(f"/api/runs/{run_id}/export").text


def test_failed_ai_job_never_saves_partial_output_or_exposes_provider_errors(
    tmp_path, monkeypatch
):
    with TestClient(api.create_app(tmp_path / "ai-failure.sqlite3")) as client:
        run_id, base = walkthrough_brief(client)
        client.post("/api/settings", json={"api_key": SECRET})

        def fail(*args, **kwargs):
            raise RuntimeError(f"Upstream error containing credential {SECRET}")

        monkeypatch.setattr(api, "investigate_brief", fail)
        response = client.post(f"/api/briefs/{base['id']}/analyze")
        assert response.status_code == 202, response.text
        job = wait_job(client, response.json()["id"])
        assert job["status"] == "failed" and job["result"] is None
        assert SECRET not in json.dumps(job)
        assert len(client.get(f"/api/runs/{run_id}/briefs").json()) == 1
        assert client.get(f"/api/briefs/{base['id']}").json()["brief"] == base
