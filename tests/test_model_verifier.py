"""Verify the real-inference harness safeguards without loading ML libraries."""

import json
import os
import runpy
import sys
from pathlib import Path

import pytest


@pytest.fixture
def verifier():
    return runpy.run_path("scripts/verify_models.py")


def test_insufficient_memory_never_starts_a_child(verifier, monkeypatch):
    bounded = verifier["run_bounded"]
    monkeypatch.setitem(bounded.__globals__, "host_available_mib", lambda: 2000)
    monkeypatch.setattr(
        verifier["subprocess"],
        "Popen",
        lambda *args, **kwargs: pytest.fail("Memory preflight must prevent startup"),
    )
    result = bounded([sys.executable, "-c", "pass"], os.environ)
    assert result["status"] == "not_started"
    assert result["required_start_available_mib"] == 2798


def test_watchdog_terminates_slow_child(verifier, monkeypatch):
    bounded = verifier["run_bounded"]
    monkeypatch.setitem(bounded.__globals__, "host_available_mib", lambda: 4500)
    result = bounded(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        os.environ,
        timeout_seconds=0.05,
        progress=lambda _: None,
    )
    assert result["status"] == "terminated"
    assert result["reason"] == "Wall-time ceiling reached"
    assert result["returncode"] != 0
    assert result["elapsed_seconds"] < 5


def test_watchdog_terminates_when_host_reserve_falls(verifier, monkeypatch):
    bounded = verifier["run_bounded"]
    measurements = iter([4500, 700])
    monkeypatch.setitem(
        bounded.__globals__, "host_available_mib", lambda: next(measurements)
    )
    result = bounded(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        os.environ,
        progress=lambda _: None,
    )
    assert result["status"] == "terminated"
    assert result["reason"] == "Host available-memory safety floor reached"
    assert result["lowest_host_available_mib"] == 700


def test_report_evidence_cannot_be_overwritten(verifier, tmp_path):
    path = tmp_path / "nested" / "verification.json"
    verifier["save_report"](path, {"status": "failed"})
    with pytest.raises(FileExistsError):
        verifier["save_report"](path, {"status": "verified"})
    assert json.loads(Path(path).read_text()) == {"status": "failed"}
