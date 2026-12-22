"""Wires the real pieces together."""

from __future__ import annotations

import json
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


class Ledger:
    """What has been spent on paid batches, kept on disk so the cap holds across launches and failures."""

    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "spend.jsonl"

    def add(self, label: str, usd: float) -> None:
        if usd:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"label": label, "usd": round(usd, 6)}) + "\n")

    def total(self) -> float:
        if not self.path.exists():
            return 0.0
        return sum(json.loads(line)["usd"] for line in self.path.read_text(encoding="utf-8").splitlines() if line)


def recordings_dir() -> Path:
    """The repository's recordings when run from a checkout, so `pip install .` cannot hide them away."""
    local = Path("crosscheck/recordings")
    return local if local.is_dir() else RECORDINGS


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
