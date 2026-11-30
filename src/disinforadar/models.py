"""Optional genuine inference. Absence and domain mismatch are never fake scores."""

import hashlib
import importlib.util
import os
from collections import OrderedDict
from contextlib import contextmanager
from functools import lru_cache
from threading import RLock

from .contracts import Signal, utc_now
from .scoring import fake_probability

FAKE_MODEL = "hamzab/roberta-fake-news-classification"
EMOTION_MODEL = "SamLowe/roberta-base-go_emotions"
FAKE_REVISION = "648014ea36ff8aff85b6a6ee25e77579c27bcf19"
EMOTION_REVISION = "d75048347613a25d77de8cf6412eaae9fa7b26be"
THREAT_EMOTIONS = {
    "anger",
    "fear",
    "disgust",
    "annoyance",
    "disapproval",
    "nervousness",
}
PIPELINE_FAILURES = {}
_ENABLED_OVERRIDE = None
_LOADED_MODELS = {}
_SCORE_CACHE = OrderedDict()
_CACHE_LIMIT = 256
_STATE_LOCK = RLock()
_INFERENCE_LOCK = RLock()
_CACHE_GENERATION = 0


def models_enabled():
    """Return the effective process-local setting without importing optional ML libraries."""
    with _STATE_LOCK:
        return (
            os.environ.get("DISINFORADAR_ENABLE_MODELS") == "1"
            if _ENABLED_OVERRIDE is None
            else _ENABLED_OVERRIDE
        )


def configure_models(enabled: bool):
    """Toggle inference for subsequent work; enabling never triggers a model download."""
    if not isinstance(enabled, bool):
        raise ValueError("enabled must be a boolean")
    global _ENABLED_OVERRIDE
    with _STATE_LOCK:
        _ENABLED_OVERRIDE = enabled
    return model_status()


@contextmanager
def model_configuration(enabled):
    """Scope server preferences to its lifetime, including embedded/test servers."""
    global _ENABLED_OVERRIDE
    with _STATE_LOCK:
        previous = _ENABLED_OVERRIDE
    configure_models(enabled)
    try:
        yield
    finally:
        with _STATE_LOCK:
            _ENABLED_OVERRIDE = previous


def _revision(kind):
    return os.environ.get(
        f"DISINFORADAR_{kind.upper()}_REVISION",
        FAKE_REVISION if kind == "fake" else EMOTION_REVISION,
    )


def model_status():
    """A lightweight, secret-free status response suitable for the local dashboard."""
    dependencies = {}
    for package in ("transformers", "torch"):
        try:
            dependencies[package] = importlib.util.find_spec(package) is not None
        except (ImportError, ValueError):
            dependencies[package] = False
    enabled = models_enabled()
    with _STATE_LOCK:
        models = {}
        for kind, identifier in (("fake", FAKE_MODEL), ("emotion", EMOTION_MODEL)):
            failure = PIPELINE_FAILURES.get(kind)
            loaded = _LOADED_MODELS.get(kind)
            state = (
                "disabled"
                if not enabled
                else "failed"
                if failure
                else "loaded"
                if loaded
                else "not_loaded"
                if all(dependencies.values())
                else "missing_dependencies"
            )
            models[kind] = {
                "model_id": identifier,
                "revision": loaded or _revision(kind),
                "status": state,
                "loaded": loaded is not None,
                "failure": failure,
            }
        cache_entries = len(_SCORE_CACHE)
    return {
        "enabled": enabled,
        "setting_scope": "server_process",
        "dependencies": dependencies,
        "supported_languages": ["en"],
        "models": models,
        "cache_entries": cache_entries,
        "cache_capacity": _CACHE_LIMIT,
        "bot": {
            "status": "unavailable",
            "reason": "No validated account model for this platform",
        },
        "interpretation": "Experimental text signals; not verified truth or calibrated campaign risk",
    }


def reset_model_failures(kind: str | None = None):
    """Permit an explicit retry after setup changes, without restarting the server."""
    if kind not in (None, "fake", "emotion"):
        raise ValueError("Unknown model kind")
    global _CACHE_GENERATION
    with _STATE_LOCK:
        _CACHE_GENERATION += 1
        selected = (kind,) if kind else ("fake", "emotion")
        for name in selected:
            PIPELINE_FAILURES.pop(name, None)
        _SCORE_CACHE.clear()
        # functools exposes only a whole-cache reset. Clear both status entries too.
        clear = getattr(load_pipeline, "cache_clear", None)
        if clear:
            clear()
        _LOADED_MODELS.clear()
    return model_status()


def format_news_input(title, text):
    return f"<title>{title}<content>{text}<end>"


def serialize_signals(result, post):
    assessed_at = utc_now().isoformat()
    return {
        key: {
            **value.model_dump(),
            "target_id": post.author_identity if key == "bot" else post.identity,
            "input_sha256": input_hash(post),
            "assessed_at": assessed_at,
        }
        for key, value in result.items()
    }


@lru_cache(maxsize=2)
def load_pipeline(kind):
    from transformers import pipeline

    model = FAKE_MODEL if kind == "fake" else EMOTION_MODEL
    revision = _revision(kind)
    return pipeline(
        "text-classification",
        model=model,
        revision=revision,
        top_k=None,
        device=int(os.environ.get("DISINFORADAR_MODEL_DEVICE", "-1")),
    )


def score_post(post):
    result = {
        "fake": Signal(
            status="unavailable",
            reason="Text models disabled; enable optional inference explicitly",
        ),
        "emotion": Signal(
            status="unavailable",
            reason="Text models disabled; enable optional inference explicitly",
        ),
        "bot": Signal(
            status="unavailable",
            reason="No validated account model for this platform; Instagram pilot is not applied",
        ),
    }
    if not models_enabled():
        return serialize_signals(result, post)
    if not post.language or post.language.split("-")[0].lower() != "en":
        for key in ("fake", "emotion"):
            result[key] = Signal(
                status="unsupported_input",
                reason="Pilot text checkpoints support declared English input only",
            )
        return serialize_signals(result, post)
    for kind, model in (("fake", FAKE_MODEL), ("emotion", EMOTION_MODEL)):
        if not models_enabled():
            break
        # Repeated social posts share inference, while provenance is serialized per post.
        cache_key = (kind, _revision(kind), input_hash(post), id(load_pipeline))
        with _INFERENCE_LOCK:
            if not models_enabled():
                break
            with _STATE_LOCK:
                generation = _CACHE_GENERATION
                failure = PIPELINE_FAILURES.get(kind)
                cached = _SCORE_CACHE.get(cache_key)
                if cached:
                    _SCORE_CACHE.move_to_end(cache_key)
            if failure:
                result[kind] = Signal(status="failed", reason=failure, model_id=model)
                continue
            if cached:
                result[kind] = cached.model_copy(deep=True)
                continue
            try:
                classifier = load_pipeline(kind)
                # This checkpoint documents explicit title/content markers. Social text is still out of domain.
                text = format_news_input("", post.text) if kind == "fake" else post.text
                output = classifier(
                    text, truncation=True, max_length=512 if kind == "fake" else 256
                )
                if output and isinstance(output[0], list):
                    output = output[0]
                if kind == "fake":
                    score = fake_probability(output)
                else:
                    threat_scores = [
                        p["score"] for p in output if p["label"] in THREAT_EMOTIONS
                    ]
                    if not threat_scores:
                        raise ValueError("No supported emotion labels returned")
                    score = max(threat_scores)
                revision = getattr(classifier.model.config, "_commit_hash", None)
                result[kind] = Signal(
                    status="available",
                    score=score,
                    model_id=model,
                    revision=revision,
                    label_mapping={
                        str(k): v for k, v in classifier.model.config.id2label.items()
                    },
                    reason="Experimental transfer from article/Reddit training data; not fact verification",
                )
                with _STATE_LOCK:
                    if generation == _CACHE_GENERATION:
                        _LOADED_MODELS[kind] = revision or _revision(kind)
                        _SCORE_CACHE[cache_key] = result[kind].model_copy(deep=True)
                        while len(_SCORE_CACHE) > _CACHE_LIMIT:
                            _SCORE_CACHE.popitem(last=False)
            except Exception as exc:
                reason = f"{type(exc).__name__}: optional inference failed; correct model setup and retry from Settings"
                with _STATE_LOCK:
                    if generation == _CACHE_GENERATION:
                        PIPELINE_FAILURES[kind] = reason
                result[kind] = Signal(status="failed", reason=reason, model_id=model)
    return serialize_signals(result, post)


def input_hash(post):
    return hashlib.sha256(post.text.encode("utf-8")).hexdigest()
