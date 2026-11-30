import json
import threading
import time

import pytest

from disinforadar.jobs import JobManager, JobQueueFull, PeriodicMonitor, SafeJobError


def await_job(manager, job_id):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        job = manager.get(job_id)
        if job["status"] in {"succeeded", "failed"}:
            return job
        threading.Event().wait(0.005)
    raise AssertionError("Background job did not finish")


def test_job_progress_deduplication_and_result_isolation():
    manager = JobManager(max_workers=1)
    started = threading.Event()
    release = threading.Event()

    def work(progress):
        progress(1, 3, "Assessing observations")
        started.set()
        assert release.wait(2)
        return {"updated": 3}

    try:
        job = manager.submit("rescore", "run-1", work, with_progress=True)
        assert started.wait(1)
        assert manager.get(job["id"])["progress"]["completed"] == 1
        duplicate = manager.submit("rescore", "run-1", lambda: pytest.fail("duplicate"))
        assert duplicate["id"] == job["id"]
        assert len(manager.list("run-1")) == 1
        assert manager.list("other-run") == []
        release.set()
        complete = await_job(manager, job["id"])
        assert complete["status"] == "succeeded"
        assert complete["progress"] == {
            "completed": 3,
            "total": 3,
            "message": "Complete",
        }
        assert complete["started_at"] and complete["finished_at"]
        complete["result"]["updated"] = 999
        assert manager.get(job["id"])["result"] == {"updated": 3}
        json.dumps(manager.list())
    finally:
        release.set()
        manager.shutdown()


def test_active_queue_is_bounded_and_completed_history_is_evicted():
    manager = JobManager(max_workers=1, max_pending=1, max_jobs=2)
    started = threading.Event()
    release = threading.Event()

    def slow():
        started.set()
        assert release.wait(2)

    try:
        first = manager.submit("poll", "one", slow)
        assert started.wait(1)
        second = manager.submit("poll", "two", lambda: {"ok": True})
        assert second["status"] == "queued"
        with pytest.raises(JobQueueFull):
            manager.submit("poll", "three", lambda: None)
        release.set()
        assert await_job(manager, first["id"])["status"] == "succeeded"
        assert await_job(manager, second["id"])["status"] == "succeeded"
        third = manager.submit("poll", "three", lambda: {"ok": True})
        await_job(manager, third["id"])
        assert manager.get(first["id"]) is None
        assert len(manager.list()) == 2
    finally:
        release.set()
        manager.shutdown()
    with pytest.raises(RuntimeError, match="stopping"):
        manager.submit("poll", "four", lambda: None)


def test_unexpected_errors_do_not_expose_credentials_and_worker_recovers():
    manager = JobManager(max_workers=1)

    def fail():
        raise RuntimeError("Authorization: Bearer sk-secret-credential")

    try:
        failed = manager.submit("investigate", "run-1", fail)
        status = await_job(manager, failed["id"])
        assert status["status"] == "failed"
        assert status["error"] and "secret" not in json.dumps(status)
        next_job = manager.submit("investigate", "run-1", lambda: {"ok": True})
        assert await_job(manager, next_job["id"])["status"] == "succeeded"
        invalid = manager.submit("invalid-result", "run-1", lambda: float("nan"))
        assert await_job(manager, invalid["id"])["status"] == "failed"
    finally:
        manager.shutdown()


def test_shutdown_cancels_waiting_work_without_executing_it():
    manager = JobManager(max_workers=1)
    started = threading.Event()
    release = threading.Event()
    executed = threading.Event()

    def blocking():
        started.set()
        assert release.wait(2)

    first = manager.submit("poll", "one", blocking)
    try:
        assert started.wait(1)
        waiting = manager.submit("poll", "two", executed.set)
        manager.shutdown(wait=False)
        cancelled = manager.get(waiting["id"])
        assert cancelled["status"] == "failed"
        assert "cancelled" in cancelled["error"]
        assert not executed.is_set()
    finally:
        release.set()
        manager.shutdown()
    assert manager.get(first["id"])["status"] == "succeeded"


def test_only_explicitly_sanitized_job_errors_are_returned():
    manager = JobManager(max_workers=1)

    def safe_failure():
        raise SafeJobError("Configure an accessible OpenAI model before retrying.")

    def long_failure():
        raise SafeJobError("A" * 300)

    try:
        safe = manager.submit("investigate", "one", safe_failure)
        assert await_job(manager, safe["id"])["error"].startswith("Configure")
        bounded = manager.submit("investigate", "one", long_failure)
        assert len(await_job(manager, bounded["id"])["error"]) == 240
    finally:
        manager.shutdown()


def test_monitor_reconciles_persisted_sources_and_isolates_errors():
    rows = [
        {"run_id": "one", "interval_seconds": 30},
        {"run_id": "two", "interval_seconds": 60},
        {"run_id": "invalid", "interval_seconds": 1},
    ]
    calls = []

    def callback(run_id):
        calls.append(run_id)
        if run_id == "one":
            raise RuntimeError("sk-secret-credential")

    monitor = PeriodicMonitor(lambda: rows, callback)
    monitor.run_once(now=100)
    assert calls == ["one", "two"]
    assert "secret" not in json.dumps(monitor.status())
    monitor.run_once(now=129)
    assert calls == ["one", "two"]
    monitor.run_once(now=130)
    assert calls == ["one", "two", "one"]
    rows[:] = [{"run_id": "two", "interval_seconds": 30}]
    monitor.run_once(now=131)
    assert calls[-1] == "two"
    assert set(monitor.status()["sources"]) == {"two"}
    rows.clear()
    monitor.run_once(now=200)
    assert not monitor.status()["sources"]


def test_monitor_starts_once_and_stops_cleanly():
    called = threading.Event()
    monitor = PeriodicMonitor(
        lambda: [{"run_id": "one", "interval_seconds": 30}],
        lambda run_id: called.set(),
        tick_seconds=0.01,
    )
    try:
        monitor.start()
        monitor.start()
        assert called.wait(1)
        assert monitor.status()["running"]
    finally:
        monitor.stop()
    assert not monitor.status()["running"]


def test_monitor_settings_failure_is_safe_and_recovers():
    reads = 0
    called = []

    def enabled():
        nonlocal reads
        reads += 1
        if reads == 1:
            raise RuntimeError("https://token-secret@provider.example")
        return [{"run_id": "one", "interval_seconds": 30}]

    monitor = PeriodicMonitor(enabled, called.append)
    monitor.run_once(now=100)
    assert monitor.status()["error"]
    assert "secret" not in json.dumps(monitor.status())
    monitor.run_once(now=101)
    assert monitor.status()["error"] is None
    assert called == ["one"]
