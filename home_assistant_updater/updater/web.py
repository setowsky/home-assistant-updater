"""Ingress server and the process lifecycle."""

import asyncio
import csv
import io
import json
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .activity import live_activity
from .engine import Engine
from .ha import APIError, HomeAssistant
from .integration import command_loop, state_loop
from .messages import LABELS
from .policy import Mode, Settings, next_window, plan
from .store import Store

STATIC = Path(__file__).parent / "static"
INGRESS = "172.30.32.2"


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    component: str | None = Field(default=None, max_length=180)


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    component: str = Field(max_length=180)
    enabled: bool | None = None
    skip: str | None = Field(default=None, max_length=180)
    unskip: bool = False


def lock_data(data):
    # File descriptor is held for the life of the worker and automatically released after termination.
    import fcntl

    handle = (data / "updater.lock").open("a", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise
    return handle


def create_app(engine=None, *, ingress=INGRESS):
    @asynccontextmanager
    async def lifespan(app):
        if engine is not None:
            app.state.engine = engine
            yield
            return
        data = Path("/data")
        data.mkdir(exist_ok=True)
        with lock_data(data):
            store = Store(data / "updater.sqlite")
            options = data / "options.json"
            if store.get("settings") is None and options.is_file():
                initial = json.loads(options.read_text(encoding="utf-8"))
                store.put(settings=Settings(
                    mode=initial.get("initial_mode", Mode.AUTOMATIC),
                    language=initial.get("initial_language", "en"),
                ).model_dump(mode="json"))
            ha = HomeAssistant(os.environ["SUPERVISOR_TOKEN"])
            app.state.engine = Engine(store, ha)
            worker = app.state.engine
            tasks = [asyncio.create_task(task) for task in (worker.run(), command_loop(worker), state_loop(worker))]
            try:
                yield
            finally:
                for task in tasks:
                    task.cancel()
                with suppress(asyncio.CancelledError):
                    await asyncio.gather(*tasks, return_exceptions=True)
                await ha.close()
                store.close()

    app = FastAPI(
        lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )

    @app.middleware("http")
    async def guard(request, call_next):
        peer = request.client.host if request.client else ""
        if request.url.path == "/healthz" and peer == "127.0.0.1":
            return Response("ok", media_type="text/plain")
        if peer != ingress:
            return Response(status_code=403)
        if request.method in {"POST", "PUT"} and request.headers.get("x-updater-request") != "1":
            return Response(status_code=403)
        if request.method in {"POST", "PUT"}:
            length = request.headers.get("content-length", "0")
            if not length.isascii() or not length.isdigit() or int(length) > 65536:
                return Response(status_code=413)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'self'; "
            "form-action 'self'; base-uri 'none'; object-src 'none'"
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(APIError)
    async def upstream_error(_request, exc):
        return JSONResponse(status_code=503, content={"detail": exc.code})

    @app.exception_handler(RequestValidationError)
    async def sanitized_http_error(_request, _exc):
        return JSONResponse(status_code=422, content={"detail": "invalid_settings"})

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/healthz")
    async def health():
        return Response("ok", media_type="text/plain")

    @app.get("/api/status")
    async def status(request: Request):
        worker = request.app.state.engine
        settings = worker.db.settings()
        now = worker.clock()
        items, system = worker.snapshot()
        _, blocked = plan(items, settings, now)
        session = worker.db.get("session")
        succeeded, errors = worker.db.counts()
        next_slot = next_window(now, worker.zone(system), settings) if (
            system.get("timezone") and settings.mode in {Mode.AUTOMATIC, Mode.SAFE}
            and not worker.db.get("paused")
        ) else None
        return {
            "items": items, "system": system, "blocked": blocked,
            "settings": settings, "session": session, "checked": worker.db.get("scan"),
            "last_session": worker.db.get("last_session"), "next": next_slot,
            "activity": live_activity(worker, session, system, settings, now, items),
            "paused": bool(worker.db.get("paused")), "updated": succeeded, "errors": errors,
            "last_backup": next(iter(worker.db.backups()), None),
            "message": worker.db.get("action_status") or worker.db.get("api_error"),
            "messages": {k: v[settings.language == "pl"] for k, v in LABELS.items()},
        }

    @app.get("/api/history")
    async def history(request: Request):
        return request.app.state.engine.db.history()

    @app.get("/api/history.csv")
    async def export_csv(request: Request):
        records = request.app.state.engine.db.history()
        fields = ["date", "component", "installed", "target", "seconds", "result", "backup", "restart",
                  "error", "attempts", "session"]
        buffer = io.StringIO()
        out = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
        out.writeheader()
        for row in records:
            out.writerow({
                key: "'" + value if isinstance(value, str) and value.lstrip().startswith(
                    ("=", "+", "-", "@", "\t", "\r", "\n")) else value for key, value in row.items()
            })
        return Response("\ufeff" + buffer.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": 'attachment; filename="updater-history.csv"',
        })

    @app.get("/api/history.json")
    async def export_json(request: Request):
        return JSONResponse(request.app.state.engine.db.history(), headers={
            "Content-Disposition": 'attachment; filename="updater-history.json"',
        })

    @app.get("/api/backups")
    async def backups(request: Request):
        worker = request.app.state.engine
        own = {row["slug"]: row for row in worker.db.backups()}
        for upstream in await worker.ha.backups():
            key = upstream["slug"]
            if key not in own:
                own[key] = {field: upstream.get(field) for field in ("slug", "name", "date", "type", "size_bytes")}
                own[key]["status"] = "external"
        return sorted(own.values(), key=lambda row: row.get("date") or "", reverse=True)

    @app.get("/api/logs")
    async def logs(request: Request):
        return request.app.state.engine.db.logs()

    @app.get("/api/options")
    async def options(request: Request):
        worker = request.app.state.engine
        locations, notify = await asyncio.gather(worker.ha.locations(), worker.ha.notify_services())
        return {"locations": locations, "notifications": notify}

    @app.put("/api/settings")
    async def settings_save(request: Request, settings: Settings):
        worker = request.app.state.engine
        worker.db.put(settings=settings.model_dump(mode="json"))
        worker.wake.set()
        return settings

    @app.put("/api/preference")
    async def preference(request: Request, payload: Preference):
        worker = request.app.state.engine
        items, _ = worker.snapshot()
        if not any(row.key == payload.component for row in items):
            raise HTTPException(404, "component_missing")
        settings = worker.db.settings()
        if payload.enabled is not None:
            settings.components[payload.component] = payload.enabled
        if payload.skip:
            settings.skipped[payload.component] = payload.skip
        if payload.unskip:
            settings.skipped.pop(payload.component, None)
        worker.db.put(settings=settings.model_dump(mode="json"))
        return {"ok": True}

    @app.post("/api/preview")
    async def preview(request: Request):
        return await request.app.state.engine.preview()

    @app.post("/api/action/{command}")
    async def action(request: Request, command: str, payload: Command):
        worker = request.app.state.engine
        if command in {"pause", "resume"}:
            await worker.set_pause(command == "pause")
        elif command == "cancel_queued":
            if not worker.cancel_queued_request():
                raise HTTPException(409, "queued_request_missing")
        elif command == "apply" and worker.db.settings().mode in {Mode.NOTIFY, Mode.DRY}:
            raise HTTPException(409, "installation_disabled")
        elif command == "apply" and worker.db.get("paused"):
            raise HTTPException(409, "paused")
        elif command not in {"scan", "apply", "backup"}:
            raise HTTPException(404, "unknown_action")
        elif not worker.request(command, payload.component, run_now=command == "apply"):
            raise HTTPException(409, "queue_busy")
        return {"accepted": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
