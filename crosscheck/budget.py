"""Hard per-run limits. A call is only allowed if its worst case still fits."""

from __future__ import annotations

import time
from dataclasses import dataclass

from crosscheck.config import BudgetCfg, Settings


class BudgetExceeded(Exception):
    pass


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    cost_usd: float = 0.0


def price(settings: Settings, model: str) -> tuple[float, float]:
    return settings.prices.get(model) or settings.prices["default"]


def cost_of(settings: Settings, model: str, input_tokens: int, output_tokens: int) -> float:
    inp, out = price(settings, model)
    return (input_tokens * inp + output_tokens * out) / 1_000_000


class Budget:
    def __init__(self, limits: BudgetCfg, spent: Usage | None = None, elapsed: float = 0.0):
        self.limits = limits
        self.spent = spent or Usage()
        self.reserved_usd = 0.0
        self.reserved_tokens = 0
        self.on_spend = None  # told about each call exactly once, with what that call alone cost
        self.hold_usd = 0.0  # kept back for the writer, so a run that runs short can still report
        self._t0 = time.monotonic() - elapsed

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._t0

    def remaining_seconds(self) -> float:
        return self.limits.max_seconds - self.elapsed

    def reserve(self, usd: float, tokens: int) -> None:
        """Set aside the worst case for a call, so parallel calls cannot overshoot together."""
        if self.remaining_seconds() <= 0:
            raise BudgetExceeded("time limit reached")
        if self.spent.cost_usd + self.reserved_usd + self.hold_usd + usd > self.limits.max_usd:
            raise BudgetExceeded("cost limit reached")
        used = self.spent.input_tokens + self.spent.output_tokens
        if used + self.reserved_tokens + tokens > self.limits.max_tokens:
            raise BudgetExceeded("token limit reached")
        self.reserved_usd += usd
        self.reserved_tokens += tokens

    def settle(self, reserved_usd: float, reserved_tokens: int, actual: Usage, role: str = "") -> None:
        self.reserved_usd -= reserved_usd
        self.reserved_tokens -= reserved_tokens
        self.spent.input_tokens += actual.input_tokens
        self.spent.output_tokens += actual.output_tokens
        self.spent.searches += actual.searches
        self.spent.cost_usd += actual.cost_usd
        if self.on_spend:
            self.on_spend(role, actual)
