"""Exercise inference controls and cache behavior without downloading checkpoints."""

from collections import OrderedDict
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from disinforadar import models
from disinforadar.contracts import PostEvent


@pytest.fixture(autouse=True)
def isolated_model_state(monkeypatch):
    monkeypatch.delenv("DISINFORADAR_ENABLE_MODELS", raising=False)
    monkeypatch.setattr(models, "_ENABLED_OVERRIDE", None)
    monkeypatch.setattr(models, "PIPELINE_FAILURES", {})
    monkeypatch.setattr(models, "_LOADED_MODELS", {})
    monkeypatch.setattr(models, "_SCORE_CACHE", OrderedDict())
    monkeypatch.setattr(models, "_CACHE_GENERATION", 0)


def event(identifier="1", text="Example post", language="en"):
    return PostEvent(
        post_id=identifier,
        account_id=f"author-{identifier}",
        source="fixture",
        text=text,
        language=language,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def fixture_loader(calls):
    def load(kind):
        def classifier(text, **kwargs):
            calls.append((kind, text))
            return (
                [{"label": "FAKE", "score": 0.25}, {"label": "TRUE", "score": 0.75}]
                if kind == "fake"
                else [{"label": "fear", "score": 0.4}]
            )

        classifier.model = SimpleNamespace(
            config=SimpleNamespace(
                _commit_hash=f"fixture-{kind}",
                id2label={0: "FAKE", 1: "TRUE"} if kind == "fake" else {0: "fear"},
            )
        )
        return classifier

    return load


def test_controls_override_environment_without_loading_models(monkeypatch):
    monkeypatch.setenv("DISINFORADAR_ENABLE_MODELS", "1")
    monkeypatch.setattr(
        models,
        "load_pipeline",
        lambda _: pytest.fail("Configuration must not download a checkpoint"),
    )
    assert models.models_enabled()
    assert models.configure_models(False)["enabled"] is False
    assert models.score_post(event())["fake"]["score"] is None
    assert models.configure_models(True)["enabled"] is True
    assert models.model_status()["setting_scope"] == "server_process"
    with pytest.raises(ValueError, match="boolean"):
        models.configure_models("false")


def test_status_is_lightweight_and_reports_missing_dependencies(monkeypatch):
    monkeypatch.setattr(models.importlib.util, "find_spec", lambda _: None)
    models.configure_models(True)
    status = models.model_status()
    assert status["dependencies"] == {"transformers": False, "torch": False}
    assert status["models"]["fake"]["status"] == "missing_dependencies"
    assert status["models"]["emotion"]["revision"] == models.EMOTION_REVISION
    assert status["supported_languages"] == ["en"]
    assert status["bot"]["status"] == "unavailable"


def test_identical_text_reuses_inference_with_per_post_provenance(monkeypatch):
    calls = []
    monkeypatch.setattr(models, "load_pipeline", fixture_loader(calls))
    models.configure_models(True)
    first = models.score_post(event("1"))
    # Mutating a caller's serialized result must not mutate a cached Signal.
    first["fake"]["label_mapping"]["0"] = "changed"
    second = models.score_post(event("2"))
    assert len(calls) == 2
    assert second["fake"]["score"] == 0.25
    assert second["emotion"]["score"] == 0.4
    assert second["fake"]["label_mapping"]["0"] == "FAKE"
    assert first["fake"]["target_id"] == "fixture:1"
    assert second["fake"]["target_id"] == "fixture:2"
    assert first["fake"]["input_sha256"] == second["fake"]["input_sha256"]
    assert second["bot"]["score"] is None
    assert models.model_status()["models"]["fake"]["status"] == "loaded"


def test_cache_is_bounded_and_retry_invalidates_predictions(monkeypatch):
    calls = []
    monkeypatch.setattr(models, "load_pipeline", fixture_loader(calls))
    monkeypatch.setattr(models, "_CACHE_LIMIT", 2)
    models.configure_models(True)
    models.score_post(event(text="First"))
    models.score_post(event(text="Second"))
    assert models.model_status()["cache_entries"] == 2
    models.score_post(event(text="First"))
    assert len(calls) == 6  # The two entries for First were evicted.
    assert models.reset_model_failures()["cache_entries"] == 0
    models.score_post(event(text="First"))
    assert len(calls) == 8


def test_failure_retry_recovers_without_leaking_error_detail(monkeypatch):
    calls = []
    broken = {"fake": True}
    good_loader = fixture_loader(calls)

    def loader(kind):
        if broken.get(kind):
            calls.append((kind, "load failed"))
            raise OSError("Secret filesystem detail or token must not reach the UI")
        return good_loader(kind)

    monkeypatch.setattr(models, "load_pipeline", loader)
    models.configure_models(True)
    failed = models.score_post(event())
    assert failed["fake"]["status"] == "failed"
    assert "Secret" not in failed["fake"]["reason"]
    assert models.model_status()["models"]["fake"]["status"] == "failed"
    models.score_post(event("2"))
    assert len(calls) == 2  # One failed load, one successful emotion inference.
    broken["fake"] = False
    models.reset_model_failures("fake")
    recovered = models.score_post(event("3"))
    assert recovered["fake"]["status"] == "available"
    assert recovered["fake"]["score"] == 0.25
    with pytest.raises(ValueError, match="Unknown"):
        models.reset_model_failures("bot")


@pytest.mark.parametrize("language", [None, "ar", "fr"])
def test_language_gate_precedes_model_loading(monkeypatch, language):
    monkeypatch.setattr(
        models, "load_pipeline", lambda _: pytest.fail("Unsupported model input loaded")
    )
    models.configure_models(True)
    result = models.score_post(event(language=language))
    assert result["fake"]["status"] == "unsupported_input"
    assert result["emotion"]["status"] == "unsupported_input"
    assert result["bot"]["status"] == "unavailable"


def test_unsupported_emotion_labels_fail_instead_of_becoming_zero(monkeypatch):
    loader = fixture_loader([])

    def wrong_labels(kind):
        classifier = loader(kind)
        if kind != "emotion":
            return classifier

        def invalid_classifier(*args, **kwargs):
            return [{"label": "LABEL_0", "score": 0.5}]

        invalid_classifier.model = classifier.model
        return invalid_classifier

    monkeypatch.setattr(models, "load_pipeline", wrong_labels)
    models.configure_models(True)
    result = models.score_post(event())
    assert result["emotion"]["status"] == "failed"
    assert result["emotion"]["score"] is None
