"""Explicit class probabilities and a versioned, provisional fusion baseline."""

import math

CONFIG = {
    "version": "paper-baseline-v1",
    "weights": {"fake": 0.30, "bot": 0.30, "coordination": 0.25, "emotion": 0.15},
    "thresholds": [0.35, 0.55, 0.75],
    "levels": ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
    "coordination": {
        "version": "temporal-evidence-v1",
        "window_seconds": 900,
        "synchrony_seconds": 120,
        "text_similarity": 0.85,
        "minimum_accounts": 3,
    },
    "semantics": "Provisional review index; not a probability of deception or a validated severity scale",
}


def probability(value):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Expected a finite probability between zero and one")
    return value


def fake_probability(predictions, fake_labels=("fake",), true_labels=("true", "real")):
    """Read FAKE explicitly; complement a known TRUE label only for binary output."""
    predictions = [predictions] if isinstance(predictions, dict) else predictions
    if not predictions:
        raise ValueError("No prediction labels supplied")
    labels = {str(p["label"]).casefold(): probability(p["score"]) for p in predictions}
    fake = set(fake_labels) & labels.keys()
    if fake:
        return labels[next(iter(fake))]
    true = set(true_labels) & labels.keys()
    if len(labels) == 1 and true:
        return 1 - labels[next(iter(true))]
    raise ValueError(
        "Ambiguous class mapping: configure the FAKE and TRUE labels explicitly"
    )


def classify(score, config=None):
    config = config or CONFIG
    score = probability(score)
    return config["levels"][sum(score >= t for t in config["thresholds"])]


def fuse(signals, config=None):
    config = config or CONFIG
    missing = [key for key in config["weights"] if signals.get(key) is None]
    if missing:
        return {
            "status": "insufficient_evidence",
            "score": None,
            "level": None,
            "missing": missing,
            "contributions": {},
            "config_version": config["version"],
        }
    contributions = {
        key: weight * probability(signals[key])
        for key, weight in config["weights"].items()
    }
    score = sum(contributions.values())
    return {
        "status": "available",
        "score": score,
        "level": classify(score, config),
        "missing": [],
        "contributions": contributions,
        "config_version": config["version"],
    }
