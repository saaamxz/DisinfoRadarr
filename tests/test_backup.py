"""Workspace recovery preserves committed evidence and refuses unsafe files."""

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from disinforadar import backup
from disinforadar.contracts import PostEvent
from disinforadar.coordination import coordination_snapshot
from disinforadar.investigation import build_brief
from disinforadar.storage import Store


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "workspace.sqlite3"
    store = Store(path)
    run = store.create_run("Durable investigation", "live", "climate")
    now = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
    posts = [
        PostEvent(
            post_id=str(number),
            account_id=f"author-{number}",
            source="fixture",
            text="Public preparedness exercise scheduled today.",
            created_at=now + timedelta(seconds=number),
            observed_at=now + timedelta(seconds=10),
            urls=["https://example.org/preparedness"],
            language="en",
        )
        for number in range(3)
    ]
    signals = {
        name: {"status": "unavailable", "score": None, "reason": "Fixture"}
        for name in ("fake", "bot", "emotion")
    }
    store.add_posts(run["id"], posts, [signals] * len(posts))
    snapshot = coordination_snapshot(posts, now + timedelta(seconds=10))
    store.update_alerts(run["id"], snapshot)
    candidate = store.alerts(run["id"])[0]
    store.review(candidate["id"], "under_review", "Preserve this review history.")
    store.review(candidate["id"], "resolved", "Legitimate preparedness exercise.")
    brief = build_brief(
        store.get_run(run["id"]),
        snapshot,
        snapshot["campaigns"][0]["id"],
        store.observations(run["id"]),
    )
    store.save_brief(brief)
    store.review_brief(brief["id"], "under_review", "مراجعة محفوظة")
    store.save_settings(
        {"ai_model": "gpt-5-mini", "ai_language": "ar", "text_models_enabled": False}
    )
    store.set_monitor(run["id"], True, 90)
    store.source_state(run["id"], {**run["source_state"], "cursor": "committed-cursor"})
    return path, store, run["id"], brief["id"]


def content(path):
    connection = sqlite3.connect(path)
    try:
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        return {
            name: connection.execute(
                f'SELECT * FROM "{name}" ORDER BY rowid'
            ).fetchall()
            for name in names
        }
    finally:
        connection.close()


def assert_no_staging_files(path):
    assert not list(path.glob(".disinforadar-recovery-*"))


def test_online_backup_includes_wal_and_all_durable_workflows(workspace, tmp_path):
    source, store, run_id, brief_id = workspace
    keeper = sqlite3.connect(source)
    try:
        keeper.execute("PRAGMA journal_mode=WAL")
        keeper.execute("PRAGMA wal_autocheckpoint=0")
        keeper.execute(
            "UPDATE runs SET name=? WHERE id=?", ("Committed in live WAL", run_id)
        )
        keeper.commit()
        assert source.with_name(source.name + "-wal").stat().st_size > 0
        original = content(source)
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        destination = tmp_path / "recovery.sqlite3"
        result = backup.create_backup(source, destination)
        assert result["sha256"] == hashlib.sha256(destination.read_bytes()).hexdigest()
        assert result["bytes"] == destination.stat().st_size
        assert result["tables"]["reviews"] == 2
        assert result["tables"]["brief_reviews"] == 1
        assert content(destination) == original
        assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
        assert not destination.with_name(destination.name + "-wal").exists()
        restored = tmp_path / "restored" / "workspace.sqlite3"
        restored_metadata = backup.restore_backup(destination, restored)
        assert restored_metadata["monitoring_paused"] == 1
        recovered = Store(restored)
        assert recovered.get_run(run_id)["name"] == "Committed in live WAL"
        assert recovered.get_run(run_id)["monitor"] == {
            "enabled": False,
            "interval_seconds": 90,
        }
        assert recovered.get_brief(brief_id) == store.get_brief(brief_id)
        assert recovered.alerts(run_id) == store.alerts(run_id)
        assert recovered.settings()["ai_language"] == "ar"
        restored_rows = content(restored)
        assert {
            key: value
            for key, value in restored_rows.items()
            if key != "run_preferences"
        } == {key: value for key, value in original.items() if key != "run_preferences"}
        assert content(destination) == original
        assert store.get_run(run_id)["monitor"]["enabled"] is True
        assert_no_staging_files(tmp_path)
    finally:
        keeper.close()


@pytest.mark.parametrize("existing", ["regular", "dangling_symlink"])
@pytest.mark.parametrize("operation", [backup.create_backup, backup.restore_backup])
def test_existing_destinations_are_never_overwritten(
    workspace, tmp_path, existing, operation
):
    source, *_ = workspace
    target = tmp_path / "existing.sqlite3"
    if existing == "regular":
        target.write_bytes(b"keep this exact file")
    else:
        target.symlink_to(tmp_path / "missing-target")
    with pytest.raises(ValueError, match="never overwritten"):
        operation(source, target)
    if existing == "regular":
        assert target.read_bytes() == b"keep this exact file"
    else:
        assert target.is_symlink()
    assert_no_staging_files(tmp_path)


@pytest.mark.parametrize("kind", ["missing", "directory", "corrupt", "foreign"])
def test_recovery_rejects_non_workspaces_without_creating_output(tmp_path, kind):
    source = tmp_path / "input.sqlite3"
    if kind == "directory":
        source.mkdir()
    elif kind == "corrupt":
        source.write_bytes(b"this is not SQLite")
    elif kind == "foreign":
        with sqlite3.connect(source) as database:
            database.execute("CREATE TABLE contacts(name TEXT)")
    target = tmp_path / "output.sqlite3"
    with pytest.raises(ValueError):
        backup.restore_backup(source, target)
    assert not target.exists()
    assert_no_staging_files(tmp_path)


@pytest.mark.parametrize(
    "mutation",
    [
        "CREATE TABLE unexpected(secret TEXT)",
        "CREATE VIEW unexpected AS SELECT * FROM runs",
        "CREATE TRIGGER unexpected AFTER INSERT ON runs BEGIN DELETE FROM observations; END",
        "ALTER TABLE observations ADD COLUMN unsupported TEXT",
        "ALTER TABLE observations ADD COLUMN generated TEXT GENERATED ALWAYS AS (identity) VIRTUAL",
    ],
)
def test_recovery_rejects_unsupported_schema(workspace, tmp_path, mutation):
    source, *_ = workspace
    with sqlite3.connect(source) as database:
        database.execute(mutation)
    target = tmp_path / "unsafe.sqlite3"
    with pytest.raises(ValueError):
        backup.restore_backup(source, target)
    assert not target.exists()
    assert_no_staging_files(tmp_path)


def test_same_named_generated_application_column_is_rejected(workspace, tmp_path):
    source, *_ = workspace
    with sqlite3.connect(source) as database:
        database.execute("DROP TABLE runs")
        database.execute(
            "CREATE TABLE runs (id TEXT PRIMARY KEY, "
            "name TEXT GENERATED ALWAYS AS(id) VIRTUAL, mode TEXT, "
            "created_at TEXT, config TEXT, source_state TEXT)"
        )
    target = tmp_path / "generated-name.sqlite3"
    with pytest.raises(ValueError, match="Hidden or generated"):
        backup.restore_backup(source, target)
    assert not target.exists()
    assert_no_staging_files(tmp_path)


@pytest.mark.parametrize(
    "invalid", ["not JSON", "[]", '{"value":NaN}', '{"value":Infinity}']
)
def test_recovery_rejects_invalid_json(workspace, tmp_path, invalid):
    source, *_ = workspace
    with sqlite3.connect(source) as database:
        database.execute("UPDATE runs SET config=?", (invalid,))
    target = tmp_path / "invalid-json.sqlite3"
    with pytest.raises(ValueError):
        backup.restore_backup(source, target)
    assert not target.exists()
    assert_no_staging_files(tmp_path)


@pytest.mark.parametrize(
    "key,value",
    [
        ("api_key", "sk-secret"),
        ("ai_language", "fr"),
        ("text_models_enabled", "true"),
        ("ai_model", "contains whitespace"),
    ],
)
def test_secret_or_invalid_settings_cannot_enter_recovery(
    workspace, tmp_path, key, value
):
    source, *_ = workspace
    with sqlite3.connect(source) as database:
        database.execute(
            "INSERT OR REPLACE INTO app_settings VALUES(?,?)", (key, json.dumps(value))
        )
    with pytest.raises(ValueError, match="unsupported or secret"):
        backup.restore_backup(source, tmp_path / "invalid-settings.sqlite3")
    assert_no_staging_files(tmp_path)


def test_optional_preference_tables_are_compatible_with_older_workspace(
    workspace, tmp_path
):
    source, *_ = workspace
    with sqlite3.connect(source) as database:
        database.execute("DROP TABLE app_settings")
        database.execute("DROP TABLE run_preferences")
    destination = tmp_path / "older.sqlite3"
    metadata = backup.restore_backup(source, destination)
    assert "app_settings" not in metadata["tables"]
    assert len(Store(destination).list_runs()) == 1


def test_backup_enforces_size_bound_before_copy(workspace, tmp_path, monkeypatch):
    source, *_ = workspace
    monkeypatch.setattr(backup, "MAX_BACKUP_BYTES", 100)
    with pytest.raises(ValueError, match="256 MiB"):
        backup.create_backup(source, tmp_path / "too-large.sqlite3")
    assert_no_staging_files(tmp_path)


def test_final_atomic_publication_refuses_racing_destination(
    workspace, tmp_path, monkeypatch
):
    source, *_ = workspace
    target = tmp_path / "racing.sqlite3"
    original_link = os.link

    def racing_link(staging, destination):
        target.write_bytes(b"a file created by another process")
        return original_link(staging, destination)

    monkeypatch.setattr(backup.os, "link", racing_link)
    with pytest.raises(ValueError, match="never overwritten"):
        backup.create_backup(source, target)
    assert target.read_bytes() == b"a file created by another process"
    assert_no_staging_files(tmp_path)
