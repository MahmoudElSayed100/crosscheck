"""Settings loaded from config.yaml. Override the file with CROSSCHECK_CONFIG."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel

DEFAULT_PATH = Path(__file__).with_name("config.yaml")


class SearchCfg(BaseModel):
    provider: str = "anthropic"
    results: int = 5


class ReaderCfg(BaseModel):
    timeout_s: float = 10
    max_bytes: int = 2_000_000
    max_chars: int = 40_000
    user_agent: str = "CrosscheckResearchBot/0.1"


class LimitsCfg(BaseModel):
    max_subquestions: int = 6
    pages_per_search: int = 2
    claims_per_search: int = 3
    max_recheck_rounds: int = 2
    max_rechecks_per_round: int = 3
    concurrency: int = 4
    call_timeout_s: float = 120
    retries: int = 1


class BudgetCfg(BaseModel):
    max_usd: float = 1.5
    max_tokens: int = 1_000_000
    max_seconds: float = 600


class BatchCfg(BaseModel):
    max_usd: float = 25.0


class Settings(BaseModel):
    models: dict[str, str]
    prices: dict[str, tuple[float, float]]
    search_price_usd: float = 0.01
    search: SearchCfg = SearchCfg()
    reader: ReaderCfg = ReaderCfg()
    limits: LimitsCfg = LimitsCfg()
    budget: BudgetCfg = BudgetCfg()
    batch: BatchCfg = BatchCfg()


def load_settings(path: str | os.PathLike | None = None) -> Settings:
    path = Path(path or os.environ.get("CROSSCHECK_CONFIG") or DEFAULT_PATH)
    return Settings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
