import os
import subprocess
import sys

import pytest

from disinforadar.environment import load_environment


def test_file_settings_and_shell_precedence(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text(
        '# settings\nOPENAI_API_KEY="local-key"\n'
        'DISINFORADAR_DB="workspace.sqlite3"\n'
        "DISINFORADAR_ENABLE_MODELS=\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    monkeypatch.setenv("DISINFORADAR_DB", "shell.sqlite3")
    load_environment(path)
    assert os.environ["OPENAI_API_KEY"] == "local-key"
    assert os.environ["DISINFORADAR_DB"] == "shell.sqlite3"
    assert "DISINFORADAR_ENABLE_MODELS" not in os.environ


def test_invalid_line_does_not_expose_its_value(tmp_path):
    path = tmp_path / ".env"
    path.write_text("UNKNOWN=private-value\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 1") as error:
        load_environment(path)
    assert "private-value" not in str(error.value)


def test_cli_loads_dotenv_for_readiness(tmp_path):
    (tmp_path / ".env").write_text(
        "DISINFORADAR_DB=dotenv-workspace.sqlite3\n", encoding="utf-8"
    )
    env = os.environ.copy()
    env.pop("DISINFORADAR_DB", None)
    result = subprocess.run(
        [sys.executable, "-m", "disinforadar.cli", "--check"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert (tmp_path / "dotenv-workspace.sqlite3").is_file()
    assert '"status": "ready"' in result.stdout
