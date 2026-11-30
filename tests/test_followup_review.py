"""Regressions identified while finishing the platform's local workflows."""

import pytest
from fastapi.testclient import TestClient

from disinforadar import api, models


@pytest.mark.parametrize(
    "change",
    [{"clear_api_key": True}, {"api_key": "sk-fixture-only-never-a-real-key-123456"}],
)
def test_partial_settings_change_preserves_unrelated_preferences(
    tmp_path, monkeypatch, change
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", None)
    monkeypatch.setattr(api.PeriodicMonitor, "start", lambda self: None)
    path = tmp_path / "settings.sqlite3"
    with TestClient(api.create_app(path)) as client:
        first = client.post(
            "/api/settings",
            json={
                "ai_model": "configured-model",
                "ai_language": "ar",
                "text_models_enabled": True,
            },
        )
        assert first.status_code == 200, first.text
        updated = client.post("/api/settings", json=change)
        assert updated.status_code == 200, updated.text
        settings = updated.json()
        assert settings["ai"]["model"] == "configured-model"
        assert settings["ai"]["language"] == "ar"
        assert settings["text_models"]["enabled"] is True
        durable = client.app.state.store.settings()
        assert durable == {
            "ai_model": "configured-model",
            "ai_language": "ar",
            "text_models_enabled": True,
        }
