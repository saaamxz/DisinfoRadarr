"""Bounded in-process work and server-owned periodic source monitoring.

Job details intentionally live in memory: durable observations, source checkpoints,
and investigation results belong in the store. Unexpected exception messages are
never returned because upstream clients can embed credentials in those messages.
"""

import json
import math
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from .contracts import utc_now

ACTIVE = {"queued", "running"}


class JobQueueFull(RuntimeError):
    """The finite active queue or retained registry has reached capacity."""


class SafeJobError(RuntimeError):
    """An application-owned, sanitized failure description safe for the dashboard.

    Never construct this exception directly from an untrusted provider exception.
    """


class JobManager:
    """Keep bounded, serializable task status while avoiding duplicate work.

    ``work()`` returns a JSON-serializable result. With ``with_progress=True``,
    ``work(progress)`` can report ``progress(completed, total=None, message=None)``.
    Messages must be safe, application-owned descriptions, never upstream errors.
    ``max_pending`` counts waiting tasks in addition to ``max_workers`` tasks.
    """

    def __init__(self, max_workers=2, max_jobs=100, max_pending=16):
        if max_workers < 1 or max_jobs < 1 or max_pending < 0:
            raise ValueError("Job limits must be positive; max_pending may be zero")
        self.max_jobs = max_jobs
        self.max_active = min(max_jobs, max_workers + max_pending)
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="disinforadar-job"
        )
        self._lock = threading.RLock()
        self._jobs = OrderedDict()
        self._futures = {}
        self._closed = False

    def submit(self, kind, run_id, work, *, with_progress=False):
        if not isinstance(kind, str) or not kind or len(kind) > 100:
            raise ValueError("Job kind must contain between 1 and 100 characters")
        if not isinstance(run_id, str) or not run_id or len(run_id) > 200:
            raise ValueError("A valid run identity is required")
        if not callable(work):
            raise TypeError("Job work must be callable")
        with self._lock:
            if self._closed:
                raise RuntimeError("The background task service is stopping")
            for job in reversed(self._jobs.values()):
                if (
                    job["kind"] == kind
                    and job["run_id"] == run_id
                    and job["status"] in ACTIVE
                ):
                    return deepcopy(job)
            active = sum(job["status"] in ACTIVE for job in self._jobs.values())
            if active >= self.max_active:
                raise JobQueueFull(
                    "Background queue is full; retry after a task finishes"
                )
            while len(self._jobs) >= self.max_jobs:
                removable = next(
                    (
                        job_id
                        for job_id, job in self._jobs.items()
                        if job["status"] not in ACTIVE
                    ),
                    None,
                )
                if removable is None:
                    raise JobQueueFull("Background task registry is full")
                del self._jobs[removable]
            job_id = uuid.uuid4().hex
            job = {
                "id": job_id,
                "kind": kind,
                "run_id": run_id,
                "status": "queued",
                "created_at": utc_now().isoformat(),
                "started_at": None,
                "finished_at": None,
                "progress": {"completed": 0, "total": None, "message": "Waiting"},
                "result": None,
                "error": None,
            }
            self._jobs[job_id] = job
            try:
                future = self._executor.submit(
                    self._execute, job_id, work, with_progress
                )
            except Exception:
                del self._jobs[job_id]
                raise RuntimeError("The background task could not be queued") from None
            self._futures[job_id] = future
            future.add_done_callback(lambda done: self._finished(job_id, done))
            return deepcopy(job)

    def _finished(self, job_id, future):
        with self._lock:
            self._futures.pop(job_id, None)
            if future.cancelled() and job_id in self._jobs:
                self._jobs[job_id].update(
                    status="failed",
                    error="Task cancelled before execution while the service stopped",
                    finished_at=utc_now().isoformat(),
                )

    def _execute(self, job_id, work, with_progress):
        with self._lock:
            job = self._jobs[job_id]
            job.update(status="running", started_at=utc_now().isoformat())
            job["progress"]["message"] = "Running"
        try:

            def progress(completed, total=None, message=None):
                return self._progress(job_id, completed, total, message)

            result = work(progress) if with_progress else work()
            serialized = json.dumps(result, allow_nan=False)
            if len(serialized.encode()) > 1_000_000:
                raise ValueError("Task result exceeds the in-memory status limit")
            result = json.loads(serialized)
        except Exception as error:
            with self._lock:
                self._jobs[job_id].update(
                    status="failed",
                    error=(
                        str(error)[:240]
                        if isinstance(error, SafeJobError)
                        else "The background task failed. Check configuration and retry."
                    ),
                    finished_at=utc_now().isoformat(),
                )
            return
        with self._lock:
            job = self._jobs[job_id]
            job.update(
                status="succeeded", result=result, finished_at=utc_now().isoformat()
            )
            if job["progress"]["total"] is not None:
                job["progress"]["completed"] = job["progress"]["total"]
            job["progress"]["message"] = "Complete"

    def _progress(self, job_id, completed, total=None, message=None):
        if (
            not isinstance(completed, int)
            or isinstance(completed, bool)
            or completed < 0
        ):
            raise ValueError("Completed progress must be a nonnegative integer")
        if total is not None and (
            not isinstance(total, int) or isinstance(total, bool) or total < completed
        ):
            raise ValueError("Total progress must be an integer at least completed")
        if message is not None and not isinstance(message, str):
            raise ValueError("Progress message must be text")
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None and job["status"] == "running":
                job["progress"] = {
                    "completed": completed,
                    "total": total,
                    "message": message[:240] if message is not None else "Running",
                }

    def get(self, job_id):
        with self._lock:
            return deepcopy(self._jobs.get(job_id))

    def list(self, run_id=None):
        with self._lock:
            return [
                deepcopy(job)
                for job in reversed(self._jobs.values())
                if run_id is None or job["run_id"] == run_id
            ]

    def shutdown(self, wait=True):
        with self._lock:
            self._closed = True
        self._executor.shutdown(wait=wait, cancel_futures=True)


class PeriodicMonitor:
    """Schedule enabled sources independently of an open browser tab.

    ``get_enabled()`` reads persisted rows containing ``run_id`` and
    ``interval_seconds``. New enabled sources are due immediately. The callback
    should enqueue bounded work rather than perform blocking network I/O itself.
    A failed callback waits for the configured interval before the next attempt.
    """

    def __init__(self, get_enabled, callback, *, tick_seconds=1.0):
        if not math.isfinite(tick_seconds) or tick_seconds <= 0:
            raise ValueError("Monitoring tick must be a finite positive duration")
        self.get_enabled = get_enabled
        self.callback = callback
        self.tick_seconds = tick_seconds
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._thread = None
        self._schedule = {}
        self._last_tick_at = None
        self._last_error = None

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._loop, name="disinforadar-monitor", daemon=True
            )
            self._thread.start()

    def stop(self, timeout=5):
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=max(0, timeout))

    def _loop(self):
        while not self._stop.is_set():
            self.run_once()
            self._stop.wait(self.tick_seconds)

    def run_once(self, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            self._last_tick_at = utc_now().isoformat()
            try:
                enabled = self.get_enabled()
                rows = {}
                for row in enabled:
                    run_id = row.get("run_id")
                    interval = row.get("interval_seconds", 60)
                    if (
                        not isinstance(run_id, str)
                        or not run_id
                        or isinstance(interval, bool)
                        or not isinstance(interval, (float, int))
                        or not math.isfinite(interval)
                        or interval < 30
                    ):
                        continue
                    rows[run_id] = interval
                self._last_error = None
            except Exception:
                self._last_error = "Monitoring settings could not be read"
                return
            for run_id in set(self._schedule) - set(rows):
                del self._schedule[run_id]
            for run_id, interval in rows.items():
                state = self._schedule.setdefault(
                    run_id,
                    {"due": now, "interval": interval, "last_error": None},
                )
                if state["interval"] != interval:
                    state.update(interval=interval, due=now)
                if now < state["due"]:
                    continue
                state["due"] = now + interval
                try:
                    self.callback(run_id)
                    state["last_error"] = None
                except Exception:
                    state["last_error"] = "Monitoring task could not be scheduled"

    def status(self):
        with self._lock:
            return {
                "running": self._thread is not None and self._thread.is_alive(),
                "last_tick_at": self._last_tick_at,
                "error": self._last_error,
                "sources": {
                    run_id: {
                        "interval_seconds": item["interval"],
                        "error": item["last_error"],
                    }
                    for run_id, item in self._schedule.items()
                },
            }
