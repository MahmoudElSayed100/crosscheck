"""The real client against a faked HTTP layer: request shape, parsing and cost accounting."""

import json

import httpx2
import pytest
from anthropic import AsyncAnthropic

from crosscheck.budget import Budget, BudgetExceeded
from crosscheck.llm import AnthropicLLM, LLMError
from crosscheck.schemas import Plan

PLAN = {"sub_questions": [{"question": "q", "search_query": "s", "evidence_needed": "e"}]}


def make(settings, content, seen, stop="end_turn", usage=None):
    def handler(request):
        body = json.loads(request.content)
        seen.append((request, body))
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
            "content": content, "stop_reason": stop, "stop_sequence": None,
            "usage": usage or {"input_tokens": 1000, "output_tokens": 100}})

    client = AsyncAnthropic(api_key="test", max_retries=0,
                            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
    return AnthropicLLM(settings, client)


async def test_structured_output_and_cost(settings):
    seen = []
    llm = make(settings, [{"type": "text", "text": json.dumps(PLAN)}], seen)
    budget = Budget(settings.budget)
    plan, usage = await llm.complete("planner", "sys", "q", Plan, budget)
    body = seen[0][1]
    assert plan.sub_questions[0].search_query == "s"
    assert body["model"] == settings.models["planner"]
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["effort"] == "low"
    assert body["fallbacks"] == "default"
    assert usage.cost_usd == pytest.approx((1000 * 2 + 100 * 10) / 1e6)
    assert budget.spent.cost_usd == usage.cost_usd and budget.reserved_usd == pytest.approx(0)


async def test_refusal_is_an_error_and_is_still_billed(settings):
    llm = make(settings, [], [], stop="refusal")
    budget = Budget(settings.budget)
    with pytest.raises(LLMError, match="refusal"):
        await llm.complete("searcher", "sys", "q", Plan, budget)
    assert budget.spent.input_tokens == 1000


async def test_no_request_is_sent_when_the_worst_case_does_not_fit(settings):
    seen = []
    llm = make(settings, [], seen)
    settings.budget.max_usd = 0.0001
    with pytest.raises(BudgetExceeded):
        await llm.complete("planner", "sys", "q", Plan, Budget(settings.budget))
    assert seen == []


async def test_web_search_returns_links_and_counts_the_search_fee(settings):
    content = [
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "x"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
            {"type": "web_search_result", "url": "https://a.test", "title": "A",
             "encrypted_content": "zzz", "page_age": None}]},
    ]
    llm = make(settings, content, [], usage={"input_tokens": 5000, "output_tokens": 50,
                                             "server_tool_use": {"web_search_requests": 1,
                                                                 "web_fetch_requests": 0}})
    results, usage = await llm.web_search("x", Budget(settings.budget))
    assert results == [{"url": "https://a.test", "title": "A"}]
    assert usage.searches == 1 and usage.cost_usd > settings.search_price_usd
