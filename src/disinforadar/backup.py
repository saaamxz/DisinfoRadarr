"""Consistent, validated local SQLite recovery copies without overwriting files.

This is a workspace recovery format, not an import path for research evidence.
SQLite's online backup API includes committed WAL changes. Only recognized
application tables are accepted, and no source SQL or extensions are executed.
"""

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from . import __version__

MAX_BACKUP_BYTES = 256 * 1024 * 1024
_MAX_JSON_BYTES = 2_000_000
_MAX_SECONDS = 60
_TABLES = {
    "runs": {
        "id": "TEXT",
        "name": "TEXT",
        "mode": "TEXT",
        "created_at": "TEXT",
        "config": "TEXT",
        "source_state": "TEXT",
    },
    "observations": {
        "run_id": "TEXT",
        "identity": "TEXT",
        "created_at": "TEXT",
        "available_at": "TEXT",
        "body": "TEXT",
        "predictions": "TEXT",
        "input_hash": "TEXT",
    },
    "alerts": {
        "id": "TEXT",
        "run_id": "TEXT",
        "campaign_id": "TEXT",
        "created_at": "TEXT",
        "updated_at": "TEXT",
        "status": "TEXT",
        "body": "TEXT",
    },
    "reviews": {
        "id": "INTEGER",
        "alert_id": "TEXT",
        "at": "TEXT",
        "status": "TEXT",
        "note": "TEXT",
    },
    "briefs": {
        "id": "TEXT",
        "run_id": "TEXT",
        "campaign_id": "TEXT",
        "generated_at": "TEXT",
        "cutoff": "TEXT",
        "status": "TEXT",
        "body": "TEXT",
    },
    "brief_reviews": {
        "id": "INTEGER",
        "brief_id": "TEXT",
        "at": "TEXT",
        "status": "TEXT",
        "note": "TEXT",
    },
    "app_settings": {"key": "TEXT", "value": "TEXT"},
    "run_preferences": {
        "run_id": "TEXT",
        "archived": "INTEGER",
        "monitor_enabled": "INTEGER",
        "interval_seconds": "INTEGER",
    },
}
_REQUIRED_TABLES = set(_TABLES) - {"app_settings", "run_preferences"}
_JSON_COLUMNS = {
    "runs": ("config", "source_state"),
    "observations": ("body", "predictions"),
    "alerts": ("body",),
    "briefs": ("body",),
}


def _strict_json(value):
    if not isinstance(value, str) or len(value.encode("utf-8")) > _MAX_JSON_BYTES:
        raise ValueError("A stored JSON value exceeds the recovery limit or is invalid")

    def invalid_constant(value):
        raise ValueError("Stored JSON contains a nonfinite number")

    try:
        return json.loads(value, parse_constant=invalid_constant)
    except (TypeError, RecursionError, UnicodeError) as exc:
        raise ValueError("A stored JSON value is invalid") from exc


def _check_time(deadline):
    if time.monotonic() > deadline:
        raise ValueError("Workspace recovery exceeded its 60-second processing limit")


def _validate_database(connection, deadline):
    connection.execute("PRAGMA trusted_schema=OFF")
    connection.execute("PRAGMA query_only=ON")
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    page_count = connection.execute("PRAGMA page_count").fetchone()[0]
    page_size = connection.execute("PRAGMA page_size").fetchone()[0]
    if page_count * page_size > MAX_BACKUP_BYTES:
        raise ValueError("Workspace database exceeds the 256 MiB recovery limit")
    if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    rows = connection.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE type IN ('table','view','trigger')"
    ).fetchall()
    present = set()
    for kind, name, sql in rows:
        if kind != "table":
            raise ValueError("Workspace backups cannot contain views or triggers")
        if name == "sqlite_sequence":
            continue
        if (
            name not in _TABLES
            or not sql
            or re.search(r"\bVIRTUAL\s+TABLE\b", sql, re.I)
        ):
            raise ValueError("Database contains an unsupported application table")
        # Names come only from our static allowlist, never from interpolated input.
        columns = connection.execute(f'PRAGMA table_xinfo("{name}")').fetchall()
        if any(column[6] for column in columns):
            raise ValueError(f"Hidden or generated columns are unsupported in {name}")
        actual = {column[1]: column[2].upper() for column in columns}
        if actual != _TABLES[name]:
            raise ValueError(f"Unsupported workspace schema for {name}")
        present.add(name)
    if not _REQUIRED_TABLES <= present:
        raise ValueError("This is not a supported DisinfoRadar workspace database")
    counts = {}
    for name in sorted(present):
        _check_time(deadline)
        counts[name] = connection.execute(f'SELECT count(*) FROM "{name}"').fetchone()[
            0
        ]
        for column in _JSON_COLUMNS.get(name, ()):
            for (value,) in connection.execute(f'SELECT "{column}" FROM "{name}"'):
                _check_time(deadline)
                if not isinstance(_strict_json(value), dict):
                    raise ValueError(
                        f"Stored {name}.{column} must contain a JSON object"
                    )
    if "app_settings" in present:
        for key, raw in connection.execute("SELECT key,value FROM app_settings"):
            value = _strict_json(raw)
            valid = (
                key == "text_models_enabled"
                and isinstance(value, bool)
                or key == "ai_language"
                and value in ("en", "ar")
                or key == "ai_provider"
                and value in ("openai", "gemini")
                or key == "ai_model"
                and isinstance(value, str)
                and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,99}", value)
            )
            if not valid:
                raise ValueError(
                    "Workspace contains an unsupported or secret application setting"
                )
    return counts


def _copy_workspace(source, destination, *, pause_monitoring=False):
    source, destination = Path(source), Path(destination)
    if not source.is_file():
        raise ValueError(
            "The source workspace database does not exist or is not a file"
        )
    if source.stat().st_size > MAX_BACKUP_BYTES:
        raise ValueError("Workspace database exceeds the 256 MiB recovery limit")
    if os.path.lexists(destination):
        raise ValueError(
            "Choose a new destination path; existing files are never overwritten"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + _MAX_SECONDS
    descriptor, temporary = tempfile.mkstemp(
        prefix=".disinforadar-recovery-", suffix=".sqlite3", dir=destination.parent
    )
    os.close(descriptor)
    staging = Path(temporary)
    try:
        uri = source.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=15)) as incoming:
            incoming.execute("PRAGMA trusted_schema=OFF")
            incoming.execute("PRAGMA query_only=ON")
            # Some Python builds omit this API entirely; those builds cannot
            # load extensions. Supported builds keep the default disabled.
            disable_extensions = getattr(incoming, "enable_load_extension", None)
            if disable_extensions is not None:
                disable_extensions(False)
            _validate_database(incoming, deadline)
            page_size = incoming.execute("PRAGMA page_size").fetchone()[0]

            def progress(status, remaining, total):
                _check_time(deadline)
                if total * page_size > MAX_BACKUP_BYTES:
                    raise ValueError(
                        "Workspace database exceeds the 256 MiB recovery limit"
                    )

            with closing(sqlite3.connect(staging, timeout=15)) as outgoing:
                incoming.backup(outgoing, pages=128, progress=progress, sleep=0.05)
                # A portable download must contain committed data in one file.
                outgoing.execute("PRAGMA journal_mode=DELETE")
                counts = _validate_database(outgoing, deadline)
                monitoring_paused = 0
                if pause_monitoring and "run_preferences" in counts:
                    outgoing.execute("PRAGMA query_only=OFF")
                    monitoring_paused = outgoing.execute(
                        "UPDATE run_preferences SET monitor_enabled=0 WHERE monitor_enabled<>0"
                    ).rowcount
                    outgoing.commit()
                    counts = _validate_database(outgoing, deadline)
        size = staging.stat().st_size
        if size > MAX_BACKUP_BYTES:
            raise ValueError("Workspace database exceeds the 256 MiB recovery limit")
        digest = hashlib.sha256()
        with staging.open("rb+") as stream:
            while chunk := stream.read(1024 * 1024):
                _check_time(deadline)
                digest.update(chunk)
            os.fsync(stream.fileno())
        # A same-filesystem hard link publishes the completed file atomically and
        # fails if another process created the destination after our first check.
        try:
            os.link(staging, destination)
        except FileExistsError:
            raise ValueError(
                "Choose a new destination path; existing files are never overwritten"
            ) from None
        return {
            "application_version": __version__,
            "sha256": digest.hexdigest(),
            "bytes": size,
            "tables": counts,
            "monitoring_paused": monitoring_paused,
            "destination": str(destination.resolve()),
        }
    except sqlite3.DatabaseError as exc:
        raise ValueError(
            "The file is corrupt or is not a compatible DisinfoRadar workspace database"
        ) from exc
    finally:
        for path in (
            staging,
            Path(str(staging) + "-wal"),
            Path(str(staging) + "-shm"),
            Path(str(staging) + "-journal"),
        ):
            path.unlink(missing_ok=True)


def create_backup(source: Path, destination: Path) -> dict:
    """Write a consistent live workspace backup to a new local file."""
    return _copy_workspace(source, destination)


def restore_backup(source: Path, destination: Path) -> dict:
    """Restore a separate workspace with automatic collection safely paused.

    Evidence, preferences, intervals and source checkpoints remain intact. The
    restored copy needs an explicit monitoring restart to avoid duplicate capture
    when another instance still owns the original investigation.
    """
    return _copy_workspace(source, destination, pause_monitoring=True)
