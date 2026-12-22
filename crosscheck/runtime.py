"""Wires the real pieces together."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from crosscheck.config import Settings
from crosscheck.events import EventLog, Store
from crosscheck.llm import AnthropicLLM
from crosscheck.reader import Reader
from crosscheck.search import make_search
from crosscheck.team import run_research

RECORDINGS = Path(__file__).with_name("recordings")


def data_dir() -> Path:
    path = Path(os.environ.get("CROSSCHECK_DATA", "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


class Engine:
    def __init__(self, settings: Settings, search: str | None = None):
        self.settings = settings
        self.llm = AnthropicLLM(settings)
        self.search = make_search(settings, self.llm, search)
        self.reader = Reader(settings.reader)
        self.store = Store(data_dir() / "runs.sqlite")

    @asynccontextmanager
    async def checkpoints(self):
        async with AsyncSqliteSaver.from_conn_string(str(data_dir() / "checkpoints.sqlite")) as saver:
            yield saver

    async def run(self, question: str, log: EventLog, mode: str = "team") -> dict:
        async with self.checkpoints() as saver:
            return await run_research(question, self.settings, self.llm, self.search, self.reader,
                                      mode=mode, checkpointer=saver, log=log)
