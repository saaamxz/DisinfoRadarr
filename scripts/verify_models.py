#!/usr/bin/env python3
"""Verify both cached text checkpoints offline, in a bounded Linux subprocess.

Run with the project's optional-ML Python environment. This verifies runtime and
provenance on generated examples; it does not measure predictive accuracy. The
app's model preferences and database are never read or changed.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

TEXTS = (
    "I am furious and frightened by this dangerous threat. This is disgusting.",
    "Local volunteers will meet at the library on Friday to collect donated books.",
)
EMOTION_LABELS = (
    "admiration amusement anger annoyance approval caring confusion curiosity desire "
    "disappointment disapproval disgust embarrassment excitement fear gratitude grief "
    "joy love nervousness optimism pride realization relief remorse sadness surprise neutral"
).split()


def host_available_mib():
    """Use MemAvailable, which includes reclaimable cache, rather than MemFree."""
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024
    raise RuntimeError("Linux MemAvailable is required for the memory watchdog")


def process_rss_mib(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except (FileNotFoundError, ProcessLookupError):
        pass
    return 0


def run_bounded(
    command,
    env,
    *,
    timeout_seconds=600,
    max_rss_mib=2048,
    min_available_mib=750,
    progress=print,
):
    """Supervise one process; logs use a file so checkpoint output cannot block."""
    initial_available = host_available_mib()
    if initial_available < min_available_mib + max_rss_mib:
        return {
            "status": "not_started",
            "reason": "Insufficient host memory for the requested ceiling and safety reserve",
            "initial_host_available_mib": round(initial_available, 1),
            "required_start_available_mib": min_available_mib + max_rss_mib,
        }
    started = time.monotonic()
    peak_rss, next_progress, reason = 0, 0, None
    lowest_available = initial_available
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as log:
        process = subprocess.Popen(
            command, env=env, text=True, stdout=log, stderr=subprocess.STDOUT
        )
        try:
            while process.poll() is None:
                elapsed = time.monotonic() - started
                rss = process_rss_mib(process.pid)
                available = host_available_mib()
                peak_rss = max(peak_rss, rss)
                lowest_available = min(lowest_available, available)
                if elapsed > timeout_seconds:
                    reason = "Wall-time ceiling reached"
                elif rss > max_rss_mib:
                    reason = "Child resident-memory ceiling reached"
                elif available < min_available_mib:
                    reason = "Host available-memory safety floor reached"
                if elapsed >= next_progress:
                    progress(
                        json.dumps(
                            {
                                "progress": "running",
                                "elapsed_seconds": round(elapsed, 1),
                                "peak_rss_mib": round(peak_rss, 1),
                                "host_available_mib": round(available, 1),
                            }
                        )
                    )
                    next_progress = elapsed + 15
                if reason:
                    process.kill()
                    break
                time.sleep(0.2)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
        log.seek(0)
        output = log.read()
    result = None
    for line in output.splitlines():
        if line.startswith("RESULT_JSON:"):
            result = json.loads(line.removeprefix("RESULT_JSON:"))
    # ru_maxrss can capture a short peak between watchdog samples.
    if result and result.get("peak_rss_mib", 0) > max_rss_mib:
        reason = "Child recorded a resident-memory peak above the ceiling"
    return {
        "status": "terminated"
        if reason
        else "completed"
        if process.returncode == 0
        else "failed",
        "reason": reason,
        "returncode": process.returncode,
        "elapsed_seconds": round(time.monotonic() - started, 1),
        "watchdog_peak_rss_mib": round(peak_rss, 1),
        "initial_host_available_mib": round(initial_available, 1),
        "lowest_host_available_mib": round(lowest_available, 1),
        "worker_result": result,
        "log_tail": output[-4000:]
        if result is None
        else "\n".join(
            line for line in output.splitlines() if not line.startswith("RESULT_JSON:")
        )[-4000:],
    }


def worker():
    """Import optional ML only inside the disposable verification process."""
    import resource

    import torch
    import transformers

    from disinforadar import models
    from disinforadar.contracts import PostEvent

    torch.set_num_threads(2)
    torch.set_num_interop_threads(2)
    # Explicitly use the application's pinned defaults, even if the shell has overrides.
    os.environ["DISINFORADAR_FAKE_REVISION"] = models.FAKE_REVISION
    os.environ["DISINFORADAR_EMOTION_REVISION"] = models.EMOTION_REVISION
    models.configure_models(True)
    results = []
    for index, text in enumerate(TEXTS):
        print(
            f"Scoring generated English example {index + 1} with both checkpoints",
            flush=True,
        )
        post = PostEvent(
            post_id=f"model-smoke-{index}",
            account_id=f"verification-{index}",
            source="generated",
            text=text,
            created_at=datetime.now(timezone.utc),
            language="en",
            is_demo=True,
        )
        signals = models.score_post(post)
        results.append({"post": post.model_dump(mode="json"), "signals": signals})
        print(
            json.dumps({kind: signal["status"] for kind, signal in signals.items()}),
            flush=True,
        )
    cache_before = models.model_status()["cache_entries"]
    repeated_post = PostEvent(
        post_id="model-smoke-cache",
        account_id="different-author",
        source="generated",
        text=TEXTS[0],
        created_at=datetime.now(timezone.utc),
        language="en",
        is_demo=True,
    )
    repeated = models.score_post(repeated_post)
    status = models.model_status()
    expected = {
        "fake": (models.FAKE_MODEL, models.FAKE_REVISION, {"0": "FAKE", "1": "TRUE"}),
        "emotion": (
            models.EMOTION_MODEL,
            models.EMOTION_REVISION,
            {str(index): label for index, label in enumerate(EMOTION_LABELS)},
        ),
    }
    checks = {
        "both_text_signals_available": all(
            item["signals"][kind]["status"] == "available"
            and isinstance(item["signals"][kind]["score"], (int, float))
            and 0 <= item["signals"][kind]["score"] <= 1
            for item in results
            for kind in expected
        ),
        "bot_remains_unavailable": all(
            item["signals"]["bot"]["status"] == "unavailable"
            and item["signals"]["bot"]["score"] is None
            for item in results
        ),
        "exact_model_ids_revisions_and_label_maps": all(
            (
                item["signals"][kind]["model_id"],
                item["signals"][kind]["revision"],
                item["signals"][kind]["label_mapping"],
            )
            == specification
            for item in results
            for kind, specification in expected.items()
        ),
        "per_post_provenance": all(
            item["signals"][kind]["target_id"] == "generated:" + item["post"]["post_id"]
            and item["signals"][kind]["input_sha256"]
            == hashlib.sha256(item["post"]["text"].encode()).hexdigest()
            and item["signals"][kind]["assessed_at"]
            for item in results
            for kind in expected
        ),
        "both_checkpoints_loaded_together": all(
            status["models"][kind]["loaded"] for kind in expected
        ),
        "cache_reused_with_independent_provenance": cache_before
        == status["cache_entries"]
        == 4
        and all(
            repeated[kind]["target_id"] == repeated_post.identity
            and repeated[kind]["target_id"] != results[0]["signals"][kind]["target_id"]
            and repeated[kind]["assessed_at"]
            != results[0]["signals"][kind]["assessed_at"]
            and repeated[kind]["score"] == results[0]["signals"][kind]["score"]
            for kind in expected
        ),
    }
    report = {
        "versions": {
            "torch": torch.__version__,
            "transformers": transformers.__version__,
        },
        "results": results,
        "repeat_signals": repeated,
        "checks": checks,
        "cache_before": cache_before,
        "model_status": status,
        "peak_rss_mib": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
        ),
        "models_source_sha256": hashlib.sha256(
            Path(models.__file__).read_bytes()
        ).hexdigest(),
    }
    print("RESULT_JSON:" + json.dumps(report), flush=True)
    return 0 if all(checks.values()) else 2


def save_report(path, report):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic exclusive creation preserves earlier evidence, including failed attempts.
    with path.open("x", encoding="utf-8") as output:
        output.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        help="New JSON report path; existing files are never replaced",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python with optional torch/transformers dependencies",
    )
    parser.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._worker:
        return worker()
    timestamp = datetime.now(timezone.utc)
    path = (
        args.output
        or Path("artifacts/verification")
        / f"local-model-smoke-{timestamp:%Y%m%dT%H%M%S%fZ}.json"
    )
    if path.exists():
        parser.error(f"Report already exists; choose a new --output path: {path}")
    env = {
        **os.environ,
        "OPENBLAS_NUM_THREADS": "2",
        "OMP_NUM_THREADS": "2",
        "MKL_NUM_THREADS": "2",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "HF_HUB_DISABLE_PROGRESS_BARS": "1",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "DISINFORADAR_MODEL_DEVICE": "-1",
    }
    try:
        bounded = run_bounded(
            [args.python, "-u", str(Path(__file__).resolve()), "--_worker"],
            env,
            progress=lambda message: print(message, flush=True),
        )
    except (OSError, RuntimeError) as error:
        bounded = {"status": "not_started", "reason": str(error)}
    result = bounded.get("worker_result")
    passed = (
        bounded["status"] == "completed"
        and bool(result)
        and all(result["checks"].values())
    )
    report = {
        "schema_version": 1,
        "verification_kind": "normal_score_post_both_pinned_checkpoints",
        "status": "verified"
        if passed
        else bounded["status"]
        if bounded["status"] != "completed"
        else "failed",
        "started_at": timestamp.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Two generated English examples; runtime and provenance only, not accuracy or campaign validation",
        "server_state_changed": False,
        "network_enabled": False,
        "limits": {
            "wall_seconds": 600,
            "child_rss_mib": 2048,
            "host_available_floor_mib": 750,
            "cpu_threads": 2,
            "watchdog_poll_seconds": 0.2,
        },
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "execution": bounded,
    }
    save_report(path, report)
    print(f"{report['status']}: {path}", flush=True)
    return 0 if passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
