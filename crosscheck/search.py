"""Search behind one interface. Add a provider by writing one class with `search`."""

from __future__ import annotations

import asyncio
from typing import Protocol
from urllib.parse import quote

import httpx

from crosscheck.budget import Budget, Usage
from crosscheck.config import Settings


class SearchError(Exception):
    pass


class SearchProvider(Protocol):
    name: str

    async def search(self, query: str, budget: Budget) -> tuple[list[dict], Usage]:
        """Return [{url, title}] and what the search cost."""
        ...


class WikipediaSearch:
    """Free and keyless. Narrow, but stable enough to reproduce an evaluation."""

    name = "wikipedia"

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.n = settings.search.results
        self.client = client or httpx.AsyncClient(
            timeout=settings.reader.timeout_s, headers={"User-Agent": settings.reader.user_agent}
        )
        self.one_at_a_time = asyncio.Lock()  # their API etiquette asks for serial requests

    async def _get(self, params: dict) -> httpx.Response:
        """One request, waiting as told when rate limited."""
        async with self.one_at_a_time:
            for attempt in range(3):
                r = await self.client.get("https://en.wikipedia.org/w/api.php", params=params)
                if r.status_code != 429 or attempt == 2:
                    return r
                wait = r.headers.get("retry-after", "")
                await asyncio.sleep(min(int(wait) if wait.isdigit() else 5, 30))
        return r

    async def search(self, query, budget):
        try:
            r = await self._get({"action": "query", "list": "search", "srsearch": query[:300],
                                 "srlimit": self.n, "format": "json"})
            r.raise_for_status()
            hits = r.json()["query"]["search"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise SearchError(f"wikipedia search failed: {type(e).__name__}") from e
        base = "https://en.wikipedia.org/wiki/"
        return [{"url": base + quote(h["title"].replace(" ", "_")), "title": h["title"]} for h in hits], Usage()


class AnthropicSearch:
    """The Claude API's web search tool: open web, same API key, billed per search."""

    name = "anthropic"

    def __init__(self, settings: Settings, llm):
        self.n = settings.search.results
        self.llm = llm

    async def search(self, query, budget):
        results, usage = await self.llm.web_search(query[:300], budget)
        return results[: self.n], usage


def make_search(settings: Settings, llm, name: str | None = None) -> SearchProvider:
    name = name or settings.search.provider
    if name == "wikipedia":
        return WikipediaSearch(settings)
    if name == "anthropic":
        return AnthropicSearch(settings, llm)
    raise ValueError(f"unknown search provider {name!r}")
