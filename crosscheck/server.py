"""HTTP API and static UI. Recorded runs need no key; live runs start only when a key is present."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from crosscheck import runtime
from crosscheck.config import Settings, load_settings
from crosscheck.events import Event, EventLog, Store
from crosscheck.team import new_run_id

STATIC = Path(__file__).with_name("static")
MAX_LIVE_RUNS = 2
log_ = logging.getLogger("crosscheck")


class NewRun(BaseModel):
    question: str = Field(min_length=8, max_length=300)


def sse(event: Event) -> str:
    return f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"


def create_app(
    settings: Settings | None = None,
    engine=None,
    allow_live: bool = True,
    hosts: list[str] | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    live = allow_live and (engine is not None or runtime.has_key())
    if live and engine is None:
        engine = runtime.Engine(settings)
    store: Store = engine.store if engine else Store(":memory:")
    active: dict[str, EventLog] = {}
    tasks: set[asyncio.Task] = set()

    app = FastAPI(title="Crosscheck")
    # refuse other Host headers, so a web page cannot reach a local server through DNS rebinding
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or ["localhost", "127.0.0.1", "testserver"])

    @app.get("/api/config")
    def config():
        return {"live": live}

    @app.post("/api/runs", status_code=201)
    async def start(body: NewRun, request: Request):
        if not live:
            raise HTTPException(403, "live runs need ANTHROPIC_API_KEY on the server")
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            raise HTTPException(415, "send JSON")
        if len(active) >= MAX_LIVE_RUNS:
            raise HTTPException(429, "too many runs in progress")
        log = EventLog(new_run_id(), store)
        active[log.run_id] = log

        async def work():
            try:
                await engine.run(body.question, log)
            except Exception as e:  # the watcher must always see an ending
                log_.exception("run %s failed", log.run_id)
                log.emit("agent_failed", agent="orchestrator", error=type(e).__name__)
                log.emit("run_finished", status="failed")
            finally:
                active.pop(log.run_id, None)

        task = asyncio.create_task(work())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return {"run_id": log.run_id}

    @app.get("/api/runs")
    def runs():
        out = []
        for run_id in store.run_ids()[:30]:
            first = store.load(run_id)[0]
            out.append({"run_id": run_id, "question": first.data.get("question", "")})
        return out

    @app.get("/api/runs/{run_id}/stream")
    async def stream(run_id: str, request: Request):
        log = active.get(run_id)
        if log is None and not store.load(run_id):
            raise HTTPException(404, "no such run")
        try:
            seen = int(request.headers.get("last-event-id", -1))
        except ValueError:
            seen = -1

        async def events():
            nonlocal seen
            while True:
                changed = log.changed if log else None
                batch = log.events[seen + 1 :] if log else store.load(run_id, seen)
                for event in batch:
                    seen = event.seq
                    yield sse(event)
                    if event.type == "run_finished":
                        return
                if not log or run_id not in active:
                    if log and len(log.events) > seen + 1:
                        continue
                    yield "event: end\ndata: " + json.dumps({"seq": seen}) + "\n\n"
                    return
                try:
                    await asyncio.wait_for(changed.wait(), 15)
                except TimeoutError:
                    yield ": keep-alive\n\n"

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    if runtime.RECORDINGS.exists():
        app.mount("/recordings", StaticFiles(directory=runtime.RECORDINGS), name="recordings")
    if STATIC.exists():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="ui")
    return app
