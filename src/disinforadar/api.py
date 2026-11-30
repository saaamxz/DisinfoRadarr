"""Local-first research API and dashboard. Run one process on loopback."""

import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.background import BackgroundTask

from . import __version__
from .ai_investigation import (
    DEFAULT_MODELS,
    PROVIDER_NAMES,
    InvestigationError,
    investigate_brief,
)
from .contracts import (
    BriefCreate,
    MonitorUpdate,
    ReviewCreate,
    RunCreate,
    RunUpdate,
    SettingsUpdate,
    utc_now,
)
from .coordination import coordination_snapshot
from .ingestion import parse_posts
from .investigation import build_brief
from .jobs import JobManager, JobQueueFull, PeriodicMonitor, SafeJobError
from .models import (
    configure_models,
    model_configuration,
    model_status,
    models_enabled,
    reset_model_failures,
    score_post,
)
from .reports import render_brief_report
from .runtime import asset_root, default_database
from .scoring import CONFIG
from .sources import SourceError, fetch_hashtag, validate_hashtag
from .storage import Store


def create_app(db_path=None):
    root = asset_root()
    store = Store(db_path or default_database())
    jobs = JobManager()
    preferences = store.settings()
    credentials = {"openai": None, "gemini": None}

    @asynccontextmanager
    async def lifespan(app):
        with model_configuration(
            preferences.get(
                "text_models_enabled",
                os.environ.get("DISINFORADAR_ENABLE_MODELS") == "1",
            )
        ):
            monitor.start()
            try:
                yield
            finally:
                monitor.stop()
                jobs.shutdown(wait=True)

    app = FastAPI(
        title="DisinfoRadar Research API", version=__version__, lifespan=lifespan
    )
    app.state.store = store
    app.state.jobs = jobs

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Validation responses must never echo credential inputs.
        return JSONResponse(
            {
                "detail": "; ".join(
                    f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
                )
            },
            status_code=422,
        )

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse(
                    {"detail": "Use the dashboard and API from the same origin"},
                    status_code=403,
                )
            if len(await request.body()) > 2_000_000:
                return JSONResponse(
                    {"detail": "Request limit is two megabytes"}, status_code=413
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def require_run(run_id):
        run = store.get_run(run_id)
        if not run:
            raise HTTPException(404, "Run not found")
        return run

    def snapshot(run, cutoff=None, persist=False):
        posts, predictions = store.events(run["id"])
        if cutoff is None:
            cutoff = (
                utc_now()
                if run["mode"] == "live"
                else max(
                    ((p.observed_at or p.created_at) for p in posts), default=utc_now()
                )
            )
        if cutoff.tzinfo is None:
            raise HTTPException(422, "Analysis cutoff must have a timezone")
        result = coordination_snapshot(posts, cutoff, predictions, config=run["config"])
        if persist:
            store.update_alerts(run["id"], result)
        result["run"] = store.get_run(run["id"])
        return result

    def ingest(run, posts, progress=None):
        run = require_run(run["id"])
        if any(p.is_demo != (run["mode"] == "demo") for p in posts):
            raise HTTPException(
                422,
                "Synthetic observations belong only in demo runs; real observations belong in replay/live runs",
            )
        existing = {p.identity for p in store.events(run["id"])[0]}
        unique = {p.identity: p for p in posts if p.identity not in existing}
        if run["post_count"] + len(unique) > 5000:
            raise HTTPException(
                422,
                "This prototype bounds each run to 5,000 observations; create another capture",
            )
        fresh = list(unique.values())
        if progress:
            progress(
                0,
                len(fresh),
                "Processing observations; enabled models may download checkpoints on first use",
            )
        predictions = []
        for index, post in enumerate(fresh, 1):
            predictions.append(score_post(post))
            if progress:
                progress(index, len(fresh), "Processing imported observations")
        inserted = store.add_posts(run["id"], fresh, predictions)
        return inserted

    def submit(kind, run_id, work, **kwargs):
        try:
            return jobs.submit(kind, run_id, work, **kwargs)
        except (JobQueueFull, RuntimeError) as exc:
            raise HTTPException(409, str(exc)) from exc

    def environment_key(provider):
        if provider == "gemini":
            return (
                os.environ.get("GEMINI_API_KEY", "").strip()
                or os.environ.get("GOOGLE_API_KEY", "").strip()
            )
        return os.environ.get("OPENAI_API_KEY", "").strip()

    def selected_provider(saved=None):
        saved = store.settings() if saved is None else saved
        explicit = saved.get("ai_provider") or os.environ.get(
            "DISINFORADAR_AI_PROVIDER"
        )
        if explicit in DEFAULT_MODELS:
            return explicit
        return (
            "gemini"
            if environment_key("gemini") and not environment_key("openai")
            else "openai"
        )

    def api_key(provider=None):
        provider = provider or selected_provider()
        return credentials[provider] or environment_key(provider)

    def settings_view():
        saved = store.settings()
        provider = selected_provider(saved)
        # Legacy workspaces had only an OpenAI model preference and no provider.
        model = (
            saved.get("ai_model")
            if saved.get("ai_provider") or provider == "openai"
            else None
        )
        model = (
            model or os.environ.get("DISINFORADAR_AI_MODEL") or DEFAULT_MODELS[provider]
        )
        return {
            "text_models": model_status(),
            "ai": {
                "provider": provider,
                "provider_name": PROVIDER_NAMES[provider],
                "default_models": DEFAULT_MODELS,
                "model": model,
                "language": saved.get(
                    "ai_language", os.environ.get("DISINFORADAR_AI_LANGUAGE", "en")
                ),
                "configured": bool(api_key(provider)),
                "credential_source": "session"
                if credentials[provider]
                else "environment"
                if api_key(provider)
                else "none",
            },
            "monitoring": "Runs on the server while it is running, including when this browser is closed",
        }

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "version": __version__,
            "models_enabled": models_enabled(),
            "bot_model": "unavailable_for_target_platform",
            "investigation_workflow": "bounded_deterministic_evidence_briefs",
            "agent_workflow": "optional_evidence_grounded_cloud_analysis",
            "ai_provider": selected_provider(),
            "ai_configured": bool(api_key()),
            "monitoring": "persistent_server_scheduler",
            "scope": "Experimental coordination evidence; maliciousness and warning lead time are unvalidated",
        }

    @app.get("/api/config")
    def config():
        return CONFIG

    @app.get("/api/settings")
    def get_settings():
        return settings_view()

    @app.get("/api/monitoring")
    def monitoring_status():
        return monitor.status()

    @app.post("/api/settings")
    def save_settings(body: SettingsUpdate):
        saved = store.settings()
        provider = (
            body.ai_provider
            if "ai_provider" in body.model_fields_set
            else selected_provider(saved)
        )
        key = body.api_key.get_secret_value().strip() if body.api_key else None
        if key and (
            len(key) < 20 or not key.isascii() or any(c.isspace() for c in key)
        ):
            raise HTTPException(422, "Enter a valid API key without whitespace")
        if body.clear_api_key:
            credentials[provider] = None
        elif key:
            credentials[provider] = key
        changed = body.model_dump(
            exclude={"api_key", "clear_api_key"}, exclude_unset=True
        )
        if (
            "ai_provider" in changed
            and provider != selected_provider(saved)
            and "ai_model" not in changed
        ):
            changed["ai_model"] = DEFAULT_MODELS[provider]
        store.save_settings(changed)
        if "text_models_enabled" in changed:
            configure_models(body.text_models_enabled)
        return settings_view()

    @app.get("/api/backup")
    def backup_workspace():
        from .backup import create_backup

        temporary = tempfile.TemporaryDirectory(prefix="disinforadar-backup-")
        destination = Path(temporary.name) / "workspace.sqlite3"
        try:
            with store.lock:
                result = create_backup(store.path, destination)
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            temporary.cleanup()
            raise HTTPException(
                422, "Workspace backup could not be created: " + str(exc)
            ) from None
        return FileResponse(
            destination,
            media_type="application/vnd.sqlite3",
            filename=f"disinforadar-workspace-{utc_now().strftime('%Y%m%d-%H%M%S')}.sqlite3",
            headers={"X-Backup-SHA256": result["sha256"]},
            background=BackgroundTask(temporary.cleanup),
        )

    @app.post("/api/models/retry")
    def retry_models():
        if any(
            j["kind"] == "rescore" and j["status"] in {"queued", "running"}
            for j in jobs.list()
        ):
            raise HTTPException(
                409, "Wait for the current scoring job before resetting models"
            )
        return reset_model_failures()

    @app.get("/api/jobs")
    def list_jobs(run_id: str | None = None):
        return jobs.list(run_id=run_id)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        result = jobs.get(job_id)
        if result is None:
            raise HTTPException(
                404,
                "Job not found; completed jobs are retained for this server session",
            )
        return result

    @app.get("/api/runs")
    def list_runs(archived: bool = False):
        return store.list_runs(archived)

    @app.post("/api/runs", status_code=201)
    def new_run(body: RunCreate):
        try:
            tag = validate_hashtag(body.hashtag) if body.mode == "live" else None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return store.create_run(body.name, body.mode, tag)

    @app.post("/api/demo", status_code=201)
    def sample():
        run = store.create_run("Synthetic coordination walkthrough", "demo")
        posts = parse_posts(
            (root / "examples/coordination_walkthrough.jsonl").read_text(
                encoding="utf-8"
            )
        )
        inserted = ingest(run, posts)
        result = snapshot(run, persist=True)
        result["inserted"] = inserted
        return result

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        return require_run(run_id)

    @app.patch("/api/runs/{run_id}")
    def edit_run(run_id: str, body: RunUpdate):
        run = require_run(run_id)
        return store.update_run(
            run_id,
            body.name,
            run["archived"] if body.archived is None else body.archived,
        )

    @app.post("/api/runs/{run_id}/monitor")
    def set_monitor(run_id: str, body: MonitorUpdate):
        run = require_run(run_id)
        if run["mode"] != "live" or run["archived"]:
            raise HTTPException(422, "Monitoring requires an active live investigation")
        return store.set_monitor(run_id, body.enabled, body.interval_seconds)

    @app.post("/api/runs/{run_id}/rescore", status_code=202)
    def rescore(run_id: str):
        require_run(run_id)
        if not models_enabled():
            raise HTTPException(409, "Enable text models in Settings first")
        if not all(model_status()["dependencies"].values()):
            raise HTTPException(
                409,
                "Install optional model dependencies with: python -m pip install -e '.[models]'",
            )
        posts = store.events(run_id)[0]

        def work(progress):
            predictions = {}
            progress(
                0,
                len(posts),
                "Scoring stored observations; first use may download model checkpoints",
            )
            for index, post in enumerate(posts, 1):
                predictions[post.identity] = score_post(post)
                progress(index, len(posts), "Scoring stored observations")
            with store.lock:
                store.update_predictions(run_id, predictions)
                snapshot(require_run(run_id), persist=True)
            if predictions and all(
                p["fake"]["status"] == "failed" and p["emotion"]["status"] == "failed"
                for p in predictions.values()
            ):
                raise SafeJobError(
                    "Text inference failed for every observation. Open Settings to inspect model status, reset failures, and retry."
                )
            return {
                "scored": len(posts),
                "available": sum(
                    any(s["status"] == "available" for s in p.values())
                    for p in predictions.values()
                ),
                "model_status": model_status(),
            }

        return submit("rescore", run_id, work, with_progress=True)

    @app.post("/api/runs/{run_id}/import")
    async def import_raw(run_id: str, request: Request, background: bool = False):
        run = require_run(run_id)
        if run["mode"] == "live":
            raise HTTPException(
                422,
                "Import raw files into a replay run; live captures use the source adapter",
            )
        try:
            raw = await request.body()
            posts = parse_posts(raw.decode("utf-8-sig"))
        except (ValueError, ValidationError, UnicodeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        # Inference is synchronous but executed off the async request loop.
        from starlette.concurrency import run_in_threadpool

        def work(progress=None):
            with store.lock:
                inserted = ingest(run, posts, progress)
                result = snapshot(run, persist=True)
                result["inserted"] = inserted
                if background:
                    return {"inserted": inserted, "cutoff": result["cutoff"]}
                return result

        if background:

            def guarded_work(progress):
                try:
                    return work(progress)
                except HTTPException as exc:
                    raise SafeJobError(str(exc.detail)) from None

            return JSONResponse(
                submit(
                    f"import:{hashlib.sha256(raw).hexdigest()}",
                    run_id,
                    guarded_work,
                    with_progress=True,
                ),
                status_code=202,
            )
        return await run_in_threadpool(work)

    @app.get("/api/runs/{run_id}/snapshot")
    def get_snapshot(run_id: str, cutoff: datetime | None = None):
        return snapshot(require_run(run_id), cutoff)

    @app.get("/api/runs/{run_id}/observations")
    def observations(
        run_id: str,
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=200),
        cutoff: datetime | None = None,
        search: str | None = Query(None, max_length=200),
    ):
        run = require_run(run_id)
        if cutoff is not None:
            if cutoff.tzinfo is None:
                raise HTTPException(422, "Observation cutoff must have a timezone")
            cutoff = cutoff.astimezone(timezone.utc)
        return {
            "items": store.observations(run_id, limit, offset, cutoff, search),
            "total": store.count_observations(run_id, cutoff, search),
            "stored_total": run["post_count"],
            "offset": offset,
            "limit": limit,
        }

    @app.get("/api/runs/{run_id}/alerts")
    def alerts(run_id: str):
        require_run(run_id)
        return store.alerts(run_id)

    @app.post("/api/alerts/{alert_id}/review")
    def review(alert_id: str, body: ReviewCreate):
        if not store.review(alert_id, body.status, body.note):
            raise HTTPException(404, "Review candidate not found")
        return {"status": body.status, "saved": True}

    @app.post("/api/runs/{run_id}/poll")
    def poll(run_id: str):
        with store.lock:
            run = require_run(run_id)
            if run["mode"] != "live":
                raise HTTPException(422, "Only live runs can poll public sources")
            if run["archived"]:
                raise HTTPException(
                    422, "Restore this investigation before fetching more posts"
                )
            state = run["source_state"]
            now = utc_now()
            next_poll = state.get("next_poll_at")
            if next_poll and now < datetime.fromisoformat(next_poll):
                retry = max(
                    1, int((datetime.fromisoformat(next_poll) - now).total_seconds())
                )
                raise HTTPException(
                    429,
                    f"Next permitted source poll in {retry} seconds",
                    headers={"Retry-After": str(retry)},
                )
            state["last_attempt_at"] = now.isoformat()
            try:
                posts, next_state = fetch_hashtag(state["hashtag"], state, now)
                inserted = ingest(run, posts)
                # Advance the source checkpoint only after successful storage.
                received_at = max(
                    now,
                    datetime.fromisoformat(
                        next_state.get("last_success_at") or now.isoformat()
                    ),
                )
                next_state["next_poll_at"] = (
                    received_at + timedelta(seconds=30)
                ).isoformat()
                store.source_state(run_id, next_state)
            except SourceError as exc:
                state.update(
                    status="error",
                    error=str(exc),
                    next_poll_at=(now + timedelta(seconds=exc.retry_after)).isoformat(),
                )
                store.source_state(run_id, state)
                raise HTTPException(502, str(exc)) from exc
            except HTTPException as exc:
                if exc.status_code == 422:
                    state.update(status="capture_paused", error=str(exc.detail))
                    store.source_state(run_id, state)
                    store.set_monitor(run_id, False, run["monitor"]["interval_seconds"])
                raise
            result = snapshot(require_run(run_id), received_at, persist=True)
            result["inserted"] = inserted
            return result

    def scheduled_poll(run_id):
        run = store.get_run(run_id)
        if not run or run["archived"] or not run["monitor"]["enabled"]:
            return
        next_poll = run["source_state"].get("next_poll_at")
        if next_poll and utc_now() < datetime.fromisoformat(next_poll):
            return

        def work():
            with store.lock:
                latest = store.get_run(run_id)
                if not latest or latest["archived"] or not latest["monitor"]["enabled"]:
                    return {
                        "inserted": 0,
                        "skipped": "Monitoring paused before this queued capture started",
                    }
                try:
                    result = poll(run_id)
                    return {"inserted": result["inserted"], "cutoff": result["cutoff"]}
                except HTTPException as exc:
                    raise SafeJobError(exc.detail) from None

        submit("poll", run_id, work)

    monitor = PeriodicMonitor(store.enabled_monitors, scheduled_poll)
    app.state.monitor = monitor

    @app.post("/api/runs/{run_id}/campaigns/{campaign_id}/briefs", status_code=201)
    def investigate(run_id: str, campaign_id: str, body: BriefCreate):
        with store.lock:
            run = require_run(run_id)
            try:
                brief = build_brief(
                    run,
                    snapshot(run, body.cutoff),
                    campaign_id,
                    store.observations(run_id),
                )
                return store.save_brief(brief)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

    @app.get("/api/runs/{run_id}/briefs")
    def list_briefs(run_id: str):
        require_run(run_id)
        return store.list_briefs(run_id)

    @app.get("/api/briefs/{brief_id}")
    def get_brief(brief_id: str):
        result = store.get_brief(brief_id)
        if result is None:
            raise HTTPException(404, "Brief not found")
        return result

    @app.post("/api/briefs/{brief_id}/analyze", status_code=202)
    def analyze_brief(brief_id: str):
        base = get_brief(brief_id)["brief"]
        if base["workflow_mode"] != "deterministic_rules":
            raise HTTPException(
                409, "Choose the original rule-based brief to start another AI analysis"
            )
        options = settings_view()["ai"]
        key = api_key(options["provider"])
        if not key:
            raise HTTPException(
                409,
                f"Configure a {options['provider_name']} API key in Settings or its environment variable on the server",
            )
        if len(store.list_briefs(base["run_id"])) >= 100:
            raise HTTPException(
                409,
                "This investigation has reached its 100-brief limit; export its evidence before starting another investigation",
            )

        def work():
            try:
                enriched = investigate_brief(
                    base,
                    api_key=key,
                    model=options["model"],
                    language=options["language"],
                    provider=options["provider"],
                )
            except InvestigationError as exc:
                raise SafeJobError(str(exc)) from None
            saved = store.save_brief(enriched)
            return {"brief_id": saved["brief"]["id"], "base_brief_id": brief_id}

        return submit(f"investigate:{brief_id}", base["run_id"], work)

    @app.get("/api/briefs/{brief_id}/report", response_class=HTMLResponse)
    def report_brief(brief_id: str):
        return HTMLResponse(render_brief_report(get_brief(brief_id)))

    @app.post("/api/briefs/{brief_id}/review")
    def review_brief(brief_id: str, body: ReviewCreate):
        if not store.review_brief(brief_id, body.status, body.note):
            raise HTTPException(404, "Brief not found")
        return {"status": body.status, "saved": True}

    @app.get("/api/briefs/{brief_id}/export")
    def export_brief(brief_id: str):
        result = get_brief(brief_id)
        return Response(
            json.dumps(result, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="disinforadar-brief-{brief_id}.json"'
            },
        )

    @app.get("/api/runs/{run_id}/export")
    def export(run_id: str):
        with store.lock:
            run = require_run(run_id)
            records = store.observations(run_id)
            bundle = {
                "schema_version": 2,
                "application_version": __version__,
                "run": run,
                "observations": records,
                "snapshot": snapshot(run),
                "alerts": store.alerts(run_id),
                "briefs": [store.get_brief(b["id"]) for b in store.list_briefs(run_id)],
                "exported_at": utc_now().isoformat(),
                "limits": "No validated maliciousness, campaign ground truth, or measured warning lead time",
            }
        content = json.dumps(bundle, ensure_ascii=False, indent=2)
        return Response(
            content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="disinforadar-{run_id}.json"'
            },
        )

    @app.get("/")
    def research():
        return FileResponse(root / "web/research.html")

    @app.get("/demo")
    def legacy_demo():
        return FileResponse(root / "index.html")

    app.mount("/assets", StaticFiles(directory=root / "web"), name="assets")
    app.mount("/web", StaticFiles(directory=root / "web"), name="simulator_assets")
    return app
