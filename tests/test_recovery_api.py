"""Restore downloaded workspaces without losing evidence or restarting collectors."""

import hashlib
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from disinforadar import api
from disinforadar.cli import main
from disinforadar.storage import Store


@pytest.fixture(autouse=True)
def isolated_cli_environment(tmp_path, monkeypatch):
    # CLI tests must never load the developer's real project .env credentials.
    monkeypatch.chdir(tmp_path)
    for name in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_download_restore_reviews_and_separate_session_credentials(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(api.PeriodicMonitor, "start", lambda self: None)
    source = tmp_path / "original.sqlite3"
    with TestClient(api.create_app(source)) as client:
        snap = client.post("/api/demo").json()
        run_id = snap["run"]["id"]
        candidate = snap["campaigns"][0]["id"]
        brief = client.post(
            f"/api/runs/{run_id}/campaigns/{candidate}/briefs",
            json={"cutoff": snap["cutoff"]},
        ).json()["brief"]
        assert (
            client.post(
                f"/api/briefs/{brief['id']}/review",
                json={"status": "dismissed", "note": "Organized public exercise"},
            ).status_code
            == 200
        )
        live = client.post(
            "/api/runs",
            json={
                "name": "Recoverable collector",
                "mode": "live",
                "hashtag": "climate",
            },
        ).json()
        client.post(
            f"/api/runs/{live['id']}/monitor",
            json={"enabled": True, "interval_seconds": 300},
        )
        secret = "sk-recovery-fixture-session-only-123456789"
        client.post("/api/settings", json={"api_key": secret, "ai_language": "ar"})
        response = client.get("/api/backup")
        assert response.status_code == 200, response.text
        assert response.content.startswith(b"SQLite format 3\x00")
        assert (
            response.headers["x-backup-sha256"]
            == hashlib.sha256(response.content).hexdigest()
        )
        assert secret.encode() not in response.content
        assert "attachment" in response.headers["content-disposition"]
        downloaded = tmp_path / "downloaded.sqlite3"
        downloaded.write_bytes(response.content)

    restored = tmp_path / "recovered.sqlite3"
    monkeypatch.setattr(
        sys,
        "argv",
        ["disinforadar", "--restore", str(downloaded), "--db", str(restored)],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "restored"
    assert result["monitoring_paused"] == 1
    assert Store(downloaded).get_run(live["id"])["monitor"]["enabled"] is True
    with TestClient(api.create_app(restored)) as client:
        assert client.get(f"/api/runs/{run_id}").json()["post_count"] == 8
        recovered = client.get(f"/api/briefs/{brief['id']}").json()
        assert recovered["brief"] == brief
        assert recovered["review_status"] == "dismissed"
        assert recovered["reviews"][0]["note"] == "Organized public exercise"
        assert client.get(f"/api/runs/{live['id']}").json()["monitor"] == {
            "enabled": False,
            "interval_seconds": 300,
        }
        settings = client.get("/api/settings").json()
        assert settings["ai"]["language"] == "ar"
        assert not settings["ai"]["configured"]


def test_cli_backup_and_existing_restore_destination_are_safe(
    tmp_path, monkeypatch, capsys
):
    source = tmp_path / "workspace.sqlite3"
    store = Store(source)
    run = store.create_run("Keep this evidence", "replay")
    output = tmp_path / "backup.sqlite3"
    monkeypatch.setattr(
        sys, "argv", ["disinforadar", "--backup", str(output), "--db", str(source)]
    )
    main()
    assert json.loads(capsys.readouterr().out)["status"] == "backed_up"
    assert Store(output).get_run(run["id"])["name"] == "Keep this evidence"
    before = source.read_bytes()
    monkeypatch.setattr(
        sys, "argv", ["disinforadar", "--restore", str(output), "--db", str(source)]
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    assert source.read_bytes() == before
    monkeypatch.setattr(sys, "argv", ["disinforadar", "--restore", str(output)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_failed_download_cleans_temporary_database(tmp_path, monkeypatch):
    from disinforadar import backup

    temporary = []
    original = api.tempfile.TemporaryDirectory

    def directory(*args, **kwargs):
        result = original(*args, **kwargs)
        temporary.append(Path(result.name))
        return result

    def fail(*args):
        raise ValueError("Deliberate backup failure")

    monkeypatch.setattr(api.tempfile, "TemporaryDirectory", directory)
    monkeypatch.setattr(backup, "create_backup", fail)
    with TestClient(api.create_app(tmp_path / "db.sqlite3")) as client:
        response = client.get("/api/backup")
    assert response.status_code == 422
    assert temporary and all(not p.exists() for p in temporary)
