"""Load optional local settings without overriding the process environment."""

import os
from pathlib import Path

SUPPORTED = {
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "DISINFORADAR_AI_PROVIDER",
    "DISINFORADAR_AI_MODEL",
    "DISINFORADAR_AI_LANGUAGE",
    "DISINFORADAR_DB",
    "DISINFORADAR_ENABLE_MODELS",
    "DISINFORADAR_FAKE_REVISION",
    "DISINFORADAR_EMOTION_REVISION",
    "DISINFORADAR_MODEL_DEVICE",
}


def load_environment(path: Path | None = None):
    """Read simple KEY=value lines from the current directory's optional .env."""
    path = path or Path.cwd() / ".env"
    if not path.exists():
        return
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or key not in SUPPORTED:
            raise ValueError(f"Invalid or unsupported setting on .env line {number}")
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"Unclosed quote on .env line {number}")
            value = value[1:-1]
        if value:
            os.environ.setdefault(key, value)
