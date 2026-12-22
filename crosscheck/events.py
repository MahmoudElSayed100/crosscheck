"""The event log. Every step of a run is an event; a run can be rebuilt from its log alone."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, Field

EVENT_TYPES = {
    "run_started",
    "plan_ready",
    "search_started",
    "search_results",
    "page_read",
    "page_failed",
    "search_finished",
    "claim_proposed",
    "claim_checked",
    "recheck_started",
    "agent_failed",
    "usage",
    "budget_exhausted",
    "writing_started",
    "report_ready",
    "run_finished",
}


class Event(BaseModel):
    seq: int
    run_id: str
    t: float  # seconds since the run started
    type: str
    data: dict = Field(default_factory=dict)


class Store:
    """SQLite run history."""

    def __init__(self, path: str | Path = "data/runs.sqlite"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS events (run_id TEXT, seq INTEGER, body TEXT, PRIMARY KEY (run_id, seq))"
        )

    def append(self, event: Event) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO events VALUES (?, ?, ?)", (event.run_id, event.seq, event.model_dump_json())
            )

    def load(self, run_id: str, after: int = -1) -> list[Event]:
        rows = self.db.execute(
            "SELECT body FROM events WHERE run_id = ? AND seq > ? ORDER BY seq", (run_id, after)
        )
        return [Event.model_validate_json(body) for (body,) in rows]

    def run_ids(self) -> list[str]:
        rows = self.db.execute("SELECT run_id FROM events WHERE seq = 0 ORDER BY rowid DESC")
        return [r for (r,) in rows]


class EventLog:
    """Appends events for one run and wakes anyone watching."""

    def __init__(self, run_id: str, store: Store | None = None):
        self.run_id = run_id
        self.store = store
        self.events: list[Event] = store.load(run_id) if store else []
        offset = self.events[-1].t if self.events else 0.0
        self._t0 = time.monotonic() - offset
        self.changed = asyncio.Event()

    def emit(self, type: str, **data) -> Event:
        if type not in EVENT_TYPES:
            raise ValueError(f"unknown event type {type!r}")
        event = Event(
            seq=self.events[-1].seq + 1 if self.events else 0,
            run_id=self.run_id,
            t=round(time.monotonic() - self._t0, 3),
            type=type,
            data=data,
        )
        if self.store:
            self.store.append(event)
        self.events.append(event)
        self.changed.set()
        self.changed = asyncio.Event()
        return event


def write_jsonl(path: str | Path, events: Iterable[Event]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(e.model_dump_json() + "\n")


def read_jsonl(path: str | Path) -> list[Event]:
    with open(path, encoding="utf-8") as f:
        return [Event.model_validate(json.loads(line)) for line in f if line.strip()]
