import json
import sys

from disinforadar.cli import main
from disinforadar.runtime import REQUIRED_ASSETS, asset_root, default_database


def test_runtime_assets_and_database_override(tmp_path, monkeypatch):
    root = asset_root()
    assert all((root / relative).is_file() for relative in REQUIRED_ASSETS)
    path = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("DISINFORADAR_DB", str(path))
    assert default_database() == path


def test_readiness_check_uses_requested_database_without_a_server(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "check.sqlite3"
    monkeypatch.setattr(sys, "argv", ["disinforadar", "--check", "--db", str(path)])
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ready" and result["sqlite"] == "ok"
    assert result["database"] == str(path)
    assert path.is_file()
