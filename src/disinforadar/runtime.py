"""Locate source-checkout or installed-wheel assets and writable local data."""

import os
import sys
import sysconfig
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_ASSETS = (
    "index.html",
    "web/research.html",
    "web/research.css",
    "web/research.js",
    "web/demo.js",
    "examples/coordination_walkthrough.jsonl",
)


def asset_root():
    candidates = [SOURCE_ROOT, Path(sys.prefix) / "share/disinforadar"]
    user_base = sysconfig.get_config_var("userbase")
    if user_base:
        candidates.append(Path(user_base) / "share/disinforadar")
    for candidate in candidates:
        if all((candidate / relative).is_file() for relative in REQUIRED_ASSETS):
            return candidate
    raise RuntimeError(
        "Dashboard assets are missing. Reinstall the DisinfoRadar wheel or run from the complete source checkout."
    )


def default_database():
    override = os.environ.get("DISINFORADAR_DB")
    if override:
        return Path(override).expanduser()
    if (SOURCE_ROOT / "pyproject.toml").is_file() and (
        SOURCE_ROOT / "web/research.html"
    ).is_file():
        return SOURCE_ROOT / "data/disinforadar.sqlite3"
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local")))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    return base / "disinforadar/disinforadar.sqlite3"
