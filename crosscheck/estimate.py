"""Rough cost per question, printed before any paid batch. Real costs are recorded by each run."""

from __future__ import annotations

from crosscheck.budget import cost_of
from crosscheck.config import Settings

# (role, calls, input tokens per call, output tokens per call)
SHAPES = {
    "team": [("planner", 1, 1500, 1500), ("searcher", 8, 9000, 1000), ("skeptic", 20, 2500, 700),
             ("writer", 1, 6000, 1800)],
    "no_skeptic": [("planner", 1, 1500, 1500), ("searcher", 5, 9000, 1000), ("writer", 1, 5000, 1800)],
    "single": [("single", 1, 500, 500), ("single", 1, 14000, 2500)],
}
SEARCHES = {"team": 28, "no_skeptic": 5, "single": 3}


def per_question(settings: Settings, mode: str, provider: str) -> float:
    usd = sum(n * cost_of(settings, settings.models[role], i, o) for role, n, i, o in SHAPES[mode])
    if provider == "anthropic":
        fee = settings.search_price_usd + cost_of(settings, settings.models["search"], 10_000, 100)
        usd += SEARCHES[mode] * fee
    return usd
