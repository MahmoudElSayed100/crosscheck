"""Test double. Used by the tests only, and every run made with it is marked synthetic."""

from __future__ import annotations

import re

from crosscheck.budget import BudgetExceeded, Usage, cost_of
from crosscheck.config import Settings
from crosscheck.reader import Page, PageError
from crosscheck.schemas import (
    Findings,
    FoundClaim,
    Judgement,
    Plan,
    Queries,
    Report,
    Sentence,
    SoloAnswer,
    SoloClaim,
    SubQuestion,
)


class FakeLLM:
    synthetic = True

    def __init__(self, settings: Settings, script: dict | None = None):
        self.settings = settings
        self.script = script or {}
        self.calls: list[tuple[str, str, str]] = []

    async def complete(self, role, system, prompt, schema, budget, max_tokens=4000):
        self.calls.append((role, system, prompt))
        model = self.settings.models[role]
        worst = cost_of(self.settings, model, 2000, max_tokens)
        budget.reserve(worst, 2000 + max_tokens)
        usage = Usage(1000, 200, 0, cost_of(self.settings, model, 1000, 200))
        budget.settle(worst, 2000 + max_tokens, usage, role)
        handler = self.script.get(schema) or getattr(self, "_" + schema.__name__)
        return handler(prompt), usage

    async def web_search(self, query, budget):
        raise BudgetExceeded("the test double does not search")

    def _Plan(self, prompt):
        return Plan(sub_questions=[SubQuestion(question=f"part {i}", search_query=f"query {i}",
                                               evidence_needed="a source") for i in range(3)])

    def _Findings(self, prompt):
        sid = re.search(r"source_id: (\S+)", prompt).group(1)
        line = next(ln for ln in prompt.split(f"source_id: {sid}")[1].splitlines() if re.search("tower (is|was)", ln))
        return Findings(claims=[FoundClaim(text=line, source_id=sid, quote=line)])

    def _Judgement(self, prompt):
        return Judgement(reason="The passage says so.", supports="yes", contradiction=False,
                         contradicting_quote="")

    def _Report(self, prompt):
        ids = re.findall(r'"id": "([^"]+)"', prompt)
        return Report(short_answer=[Sentence(text="An answer.", claim_ids=ids[:1])],
                      details=[Sentence(text=f"Detail {i}.", claim_ids=[i]) for i in ids], disagreements=[])

    def _Queries(self, prompt):
        return Queries(queries=["query 0"])

    def _SoloAnswer(self, prompt):
        f = self._Findings(prompt).claims[0]
        return SoloAnswer(claims=[SoloClaim(claim_id="c1", text=f.text, source_id=f.source_id, quote=f.quote)],
                          report=Report(short_answer=[Sentence(text="An answer.", claim_ids=["c1"])],
                                        details=[], disagreements=[]))


class FakeSearch:
    name = "fake"

    def __init__(self, urls: list[str] | None = None):
        self.urls = urls or ["https://a.test/tower", "https://b.test/tower"]

    async def search(self, query, budget):
        return [{"url": u, "title": u} for u in self.urls], Usage()


class FakeReader:
    def __init__(self, pages: dict[str, str] | None = None):
        self.pages = pages or {
            "https://a.test/tower": "The tower is 330 metres tall according to its operator.\nOther text.",
            "https://b.test/tower": "Visitors say the tower is very busy in summer months.\nOther text.",
        }

    async def read(self, url):
        if url not in self.pages:
            raise PageError("HTTP 404")
        return Page(url=url, title=url, text=self.pages[url])
