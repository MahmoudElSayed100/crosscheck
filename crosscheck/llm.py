"""The only place that talks to the Claude API.

Every call reserves its worst case against the budget first, then records what it really used.
The key is read from the environment by the SDK; it is never stored, logged or sent anywhere else.
"""

from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from crosscheck.budget import Budget, Usage, cost_of
from crosscheck.config import Settings

T = TypeVar("T", bound=BaseModel)
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(Exception):
    pass


class LLM(Protocol):
    synthetic: bool

    async def complete(
        self, role: str, system: str, prompt: str, schema: type[T], budget: Budget, max_tokens: int = 4000
    ) -> tuple[T, Usage]: ...

    async def web_search(self, query: str, budget: Budget) -> tuple[list[dict], Usage]: ...


def estimate_tokens(text: str) -> int:
    return len(text) // 3 + 1  # deliberately high


class AnthropicLLM:
    synthetic = False

    def __init__(self, settings: Settings, client=None):
        from anthropic import AsyncAnthropic

        self.settings = settings
        self.client = client or AsyncAnthropic(max_retries=2, timeout=settings.limits.call_timeout_s)

    async def complete(self, role, system, prompt, schema, budget, max_tokens=4000):
        model = self.settings.models[role]
        in_est = estimate_tokens(system + prompt) + 1500  # schema overhead
        worst = cost_of(self.settings, model, in_est, max_tokens)
        budget.reserve(worst, in_est + max_tokens)
        usage = Usage()
        try:
            kwargs = dict(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=schema,
                output_config={"effort": "low"},
            )
            if "sonnet" in model:  # server-side fallback if a safety classifier declines
                response = await self.client.beta.messages.parse(
                    betas=[FALLBACK_BETA], fallbacks="default", **kwargs
                )
            else:
                response = await self.client.messages.parse(**kwargs)
            u = response.usage
            inp = u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
            usage = Usage(inp, u.output_tokens, 0, cost_of(self.settings, response.model, inp, u.output_tokens))
        except ValidationError as e:  # output cut off or off-schema; charge the worst case
            usage = Usage(in_est, max_tokens, 0, worst)
            raise LLMError(f"{role}: reply did not match the schema") from e
        finally:
            budget.settle(worst, in_est + max_tokens, usage)
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise LLMError(f"{role}: no usable output (stop_reason={response.stop_reason})")
        return response.parsed_output, usage

    async def web_search(self, query, budget):
        model = self.settings.models["search"]
        # search results come back as input tokens, so leave generous room for them
        in_est, max_tokens = 30_000, 1000
        worst = cost_of(self.settings, model, in_est, max_tokens) + self.settings.search_price_usd
        budget.reserve(worst, in_est + max_tokens)
        usage = Usage()
        try:
            response = await self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                output_config={"effort": "low"},
                tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}],
                messages=[{"role": "user", "content": f"Search the web for: {query}\nThen reply 'done'."}],
            )
            u = response.usage
            searches = getattr(u.server_tool_use, "web_search_requests", 0) if u.server_tool_use else 0
            usage = Usage(
                u.input_tokens,
                u.output_tokens,
                searches,
                cost_of(self.settings, response.model, u.input_tokens, u.output_tokens)
                + searches * self.settings.search_price_usd,
            )
        finally:
            budget.settle(worst, in_est + max_tokens, usage)
        results = []
        for block in response.content:
            if block.type == "web_search_tool_result":
                if not isinstance(block.content, list):
                    raise LLMError(f"web search failed: {block.content.error_code}")
                results += [{"url": r.url, "title": r.title} for r in block.content]
        return results, usage
