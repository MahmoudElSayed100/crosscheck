import httpx

from crosscheck.budget import Budget
from crosscheck.search import WikipediaSearch


async def test_wikipedia_waits_when_rate_limited_then_returns_links(settings):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(200, json={"query": {"search": [{"title": "Vasa (ship)"}]}})

    search = WikipediaSearch(settings, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    hits, usage = await search.search("vasa", Budget(settings.budget))
    assert len(calls) == 2 and usage.cost_usd == 0
    assert hits == [{"url": "https://en.wikipedia.org/wiki/Vasa_%28ship%29", "title": "Vasa (ship)"}]
