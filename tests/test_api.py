from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from disinforadar.api import create_app
from disinforadar.contracts import PostEvent, utc_now
from disinforadar.sources import SourceError


def test_walkthrough_persistence_reviews_and_provenance(tmp_path):
    path = tmp_path / "store.sqlite3"
    with TestClient(create_app(path)) as client:
        response = client.post("/api/demo")
        assert response.status_code == 201, response.text
        data = response.json()
        run_id = data["run"]["id"]
        assert data["run"]["post_count"] == 8
        assert len(data["campaigns"]) == 1
        assert data["campaigns"][0]["assessment"]["score"] is None
        early = client.get(
            f"/api/runs/{run_id}/snapshot", params={"cutoff": "2026-11-28T10:00:20Z"}
        ).json()
        assert not early["campaigns"]
        early_posts = client.get(
            f"/api/runs/{run_id}/observations",
            params={"cutoff": "2026-11-28T10:00:20Z"},
        ).json()
        assert early_posts["total"] == 1 and early_posts["stored_total"] == 8
        raw = Path("examples/coordination_walkthrough.jsonl").read_text()
        assert (
            client.post(f"/api/runs/{run_id}/import", content=raw).json()["inserted"]
            == 0
        )
        alerts = client.get(f"/api/runs/{run_id}/alerts").json()
        assert len(alerts) == 1
        assert (
            client.post(
                f"/api/alerts/{alerts[0]['id']}/review",
                json={"status": "dismissed", "note": "Legitimate exercise"},
            ).status_code
            == 200
        )
        exported = client.get(f"/api/runs/{run_id}/export").json()
        assert exported["observations"][0]["input_hash"]
        assert exported["run"]["config"]["version"] == "paper-baseline-v1"
    with TestClient(create_app(path)) as client:
        alerts = client.get(f"/api/runs/{run_id}/alerts").json()
        assert alerts[0]["status"] == "dismissed"
        assert alerts[0]["reviews"][0]["note"] == "Legitimate exercise"


def test_demo_isolation_import_validation_and_origin(tmp_path):
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        run = client.post(
            "/api/runs", json={"name": "Real replay", "mode": "replay"}
        ).json()
        sample = Path("examples/coordination_walkthrough.jsonl").read_text()
        assert (
            client.post(f"/api/runs/{run['id']}/import", content=sample).status_code
            == 422
        )
        assert (
            client.post(
                "/api/runs", json={"mode": "live", "hashtag": "http://localhost"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/runs",
                json={"mode": "replay"},
                headers={"Origin": "https://external.example"},
            ).status_code
            == 403
        )
        assert client.get("/").status_code == 200
        assert client.get("/assets/research.js").status_code == 200


def test_live_capture_idempotency_and_cooldown(tmp_path, monkeypatch):
    now = utc_now()

    def source(tag, state, observed):
        post = PostEvent(
            post_id="actual-provider-id",
            account_id="actual-provider-author",
            source="mastodon",
            text="An actual-format source observation, without fabricated model scores.",
            created_at=now - timedelta(seconds=20),
            observed_at=observed,
            language="en",
        )
        return [post], {
            **state,
            "status": "connected",
            "cursor": "11",
            "last_success_at": observed.isoformat(),
        }

    monkeypatch.setattr("disinforadar.api.fetch_hashtag", source)
    monkeypatch.setattr("disinforadar.api.utc_now", lambda: now)
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        run = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()
        route = f"/api/runs/{run['id']}/poll"
        response = client.post(route)
        assert response.status_code == 200 and response.json()["inserted"] == 1
        assert client.post(route).status_code == 429
        monkeypatch.setattr(
            "disinforadar.api.utc_now", lambda: now + timedelta(seconds=31)
        )
        assert client.post(route).json()["inserted"] == 0
        assert client.get(f"/api/runs/{run['id']}").json()["post_count"] == 1


def test_source_failure_is_visible_without_checkpoint_advance(tmp_path, monkeypatch):
    def fail(*args):
        raise SourceError("Provider unavailable", retry_after=90)

    monkeypatch.setattr("disinforadar.api.fetch_hashtag", fail)
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        run = client.post(
            "/api/runs", json={"mode": "live", "hashtag": "climate"}
        ).json()
        assert client.post(f"/api/runs/{run['id']}/poll").status_code == 502
        state = client.get(f"/api/runs/{run['id']}").json()["source_state"]
        assert state["status"] == "error" and state["cursor"] is None
        assert state["next_poll_at"] and state["error"] == "Provider unavailable"


def test_distinct_components_share_accounts_without_overwriting_alerts_or_briefs(
    tmp_path,
):
    with TestClient(create_app(tmp_path / "db.sqlite3")) as client:
        run = client.post("/api/runs", json={"mode": "replay"}).json()
        records = [
            {
                "post_id": f"{label}-{i}",
                "account_id": f"a{i}",
                "source": "test",
                "text": label,
                "created_at": "2026-11-28T10:00:00Z",
                "urls": [f"https://example.org/{label}"],
            }
            for label in ("alpha", "omega")
            for i in range(3)
        ]
        snapshot = client.post(f"/api/runs/{run['id']}/import", json=records).json()
        assert len(client.get(f"/api/runs/{run['id']}/alerts").json()) == 2
        member_sets = []
        for candidate in snapshot["campaigns"]:
            response = client.post(
                f"/api/runs/{run['id']}/campaigns/{candidate['id']}/briefs",
                json={"cutoff": snapshot["cutoff"]},
            )
            assert response.status_code == 201, response.text
            member_sets.append(
                {e["post_id"] for e in response.json()["brief"]["evidence"]}
            )
        assert len(member_sets) == 2 and member_sets[0].isdisjoint(member_sets[1])
        invalid = "post_id,account_id,source,text,created_at,is_demo\np,a,test,text,2026-11-28T10:00:00Z"
        assert (
            client.post(f"/api/runs/{run['id']}/import", content=invalid).status_code
            == 422
        )
