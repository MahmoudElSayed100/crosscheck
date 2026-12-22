"""The orchestrator. It is code, not a model: it owns the graph, budgets, retries, deadlines and rechecks.

plan -> search (parallel) -> check (parallel) -> gate -> search again (up to 2 rounds) -> write
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Annotated, TypedDict
from urllib.parse import urlsplit

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from crosscheck import prompts, quotes
from crosscheck.budget import Budget, BudgetExceeded, Usage, cost_of
from crosscheck.config import Settings
from crosscheck.events import EventLog, Store
from crosscheck.llm import LLM, LLMError
from crosscheck.reader import Page, PageError, Reader
from crosscheck.schemas import Findings, Judgement, Plan, Queries, Report, SoloAnswer
from crosscheck.search import SearchError, SearchProvider
from crosscheck.state import replay

MODES = ("team", "no_skeptic", "single")
WRITER_TOKENS = 6000


def merge(a: dict, b: dict) -> dict:
    return {**a, **b}


class GraphState(TypedDict, total=False):
    question: str
    mode: str
    tasks: list[dict]
    round: int
    claims: Annotated[dict, merge]
    pages: Annotated[dict, merge]


def source_id(url: str) -> str:
    return "src-" + hashlib.sha256(url.encode()).hexdigest()[:8]


def evidence_key(url: str, quote: str) -> str:
    return f"{url} {quotes.normalise(quote)}"


@dataclass
class Run:
    """Everything one run needs that does not belong in a checkpoint."""

    settings: Settings
    llm: LLM
    search: SearchProvider
    reader: Reader
    log: EventLog
    budget: Budget

    def __post_init__(self):
        self.gate = asyncio.Semaphore(self.settings.limits.concurrency)
        self.exhausted = False
        self.budget.on_spend = self.spend

    # ---- guarded calls ----------------------------------------------------

    def spend(self, role: str, usage: Usage) -> None:
        if usage.cost_usd or usage.input_tokens:
            self.log.emit("usage", role=role, input_tokens=usage.input_tokens,
                          output_tokens=usage.output_tokens, searches=usage.searches,
                          cost_usd=usage.cost_usd)

    def out_of_budget(self, reason: str) -> None:
        if not self.exhausted:
            self.exhausted = True
            self.log.emit("budget_exhausted", reason=reason)

    async def _timed(self, coro):
        """Apply the per-call timeout and the run's deadline."""
        limit = min(self.settings.limits.call_timeout_s, max(self.budget.remaining_seconds(), 0.01))
        async with self.gate:
            return await asyncio.wait_for(coro, limit)

    async def ask(self, role: str, system: str, prompt: str, schema, max_tokens: int = 4000):
        last = None
        for _ in range(self.settings.limits.retries + 1):
            try:
                result, _usage = await self._timed(
                    self.llm.complete(role, system, prompt, schema, self.budget, max_tokens)
                )
                return result
            except BudgetExceeded as e:
                self.out_of_budget(str(e))
                raise
            except TimeoutError:
                last = LLMError(f"{role}: timed out")
            except Exception as e:  # API errors and unusable replies are retried, then reported
                last = e if isinstance(e, LLMError) else LLMError(f"{role}: {type(e).__name__}")
        raise last

    async def find(self, query: str) -> list[dict]:
        try:
            results, _usage = await self._timed(self.search.search(query, self.budget))
        except BudgetExceeded as e:
            self.out_of_budget(str(e))
            raise
        except TimeoutError as e:
            raise SearchError("search timed out") from e
        except SearchError:
            raise
        except Exception as e:
            raise SearchError(f"search failed: {type(e).__name__}") from e
        return results

    async def read(self, url: str) -> Page | None:
        try:
            async with self.gate:
                page = await asyncio.wait_for(self.reader.read(url), self.settings.reader.timeout_s * 2)
        except (PageError, TimeoutError) as e:
            self.log.emit("page_failed", url=url, error=str(e) or "timed out")
            return None
        except Exception as e:
            self.log.emit("page_failed", url=url, error=type(e).__name__)
            return None
        self.log.emit("page_read", source_id=source_id(page.url), url=page.url, title=page.title)
        return page

    async def read_some(self, results: list[dict], wanted: int) -> list[Page]:
        pages: list[Page] = []
        queue = list(results)
        while queue and len(pages) < wanted:
            batch, queue = queue[: wanted - len(pages)], queue[wanted - len(pages) :]
            got = await asyncio.gather(*(self.read(r["url"]) for r in batch))
            pages += [p for p in got if p and p.url not in {q.url for q in pages}]
        return pages

    # ---- agents -----------------------------------------------------------

    async def plan(self, state: GraphState) -> dict:
        n = self.settings.limits.max_subquestions
        try:
            plan = await self.ask("planner", prompts.PLANNER.format(n=n),
                                  f"Question: {state['question']}", Plan)
        except (LLMError, BudgetExceeded) as e:
            self.log.emit("agent_failed", agent="planner", error=str(e))
            return {"tasks": [], "round": 0}
        subs = [s.model_dump() for s in plan.sub_questions[:n]]
        self.log.emit("plan_ready", sub_questions=subs)
        tasks = [{"search_id": f"s0-{i}", "sub_question": s["question"], "query": s["search_query"],
                  "evidence_needed": s["evidence_needed"], "parent_claim": None, "mode": state["mode"]}
                 for i, s in enumerate(subs)]
        return {"tasks": tasks, "round": 0}

    async def searcher(self, task: dict) -> dict:
        search_id = task["search_id"]
        self.log.emit("search_started", search_id=search_id, sub_question=task["sub_question"],
                      query=task["query"], parent_claim=task["parent_claim"])
        try:
            results = await self.find(task["query"])
            self.log.emit("search_results", search_id=search_id, results=results)
            # a recheck has to look somewhere new, not reread the page under question
            fresh = [r for r in results if r["url"] != task.get("avoid_url")]
            pages = await self.read_some(fresh, self.settings.limits.pages_per_search)
            if not pages:
                raise SearchError("no readable pages")
            sources = {source_id(p.url): p for p in pages}
            body = "\n\n".join(
                f"source_id: {sid}\n" + prompts.fence(
                    f"{p.title}\n{quotes.best_passage(task['sub_question'], p.text, 7000)}")
                for sid, p in sources.items()
            )
            # a recheck's wording repeats a claim taken from a web page, so it is fenced like the pages
            safe = prompts.fence if task["parent_claim"] else str
            prompt = (f"Sub-question: {safe(task['sub_question'])}\n"
                      f"Evidence that would settle it: {safe(task['evidence_needed'])}\n\n{body}")
            n = self.settings.limits.claims_per_search
            findings = await self.ask("searcher", prompts.SEARCHER.format(n=n), prompt, Findings)
        except (SearchError, LLMError, BudgetExceeded) as e:
            self.log.emit("agent_failed", agent="searcher", search_id=search_id, error=str(e))
            return {}
        claims = {}
        known = set(task.get("known", []))
        new = [c for c in findings.claims
               if c.source_id in sources and evidence_key(sources[c.source_id].url, c.quote) not in known]
        for j, c in enumerate(new[:n]):
            page = sources[c.source_id]
            claim = {"claim_id": f"{search_id}-c{j}", "search_id": search_id, "text": c.text,
                     "quote": c.quote, "source_id": c.source_id, "url": page.url,
                     "parent_claim": task["parent_claim"]}
            claims[claim["claim_id"]] = {**claim, "verdict": None, "reason": "", "counter": None}
            self.log.emit("claim_proposed", **claim)
            if task.get("mode", "team") != "team" and not quotes.quote_in(c.quote, page.text):
                claims[claim["claim_id"]] = self.reject_quote(claims[claim["claim_id"]])
        if not claims:
            self.log.emit("search_finished", search_id=search_id)
        return {"claims": claims,
                "pages": {sid: {"url": p.url, "title": p.title, "text": p.text} for sid, p in sources.items()}}

    def reject_quote(self, claim: dict) -> dict:
        """The free check every setup gets: a quote that is not on the page is thrown out."""
        reason = "The quoted sentence is not on the source page."
        self.log.emit("claim_checked", claim_id=claim["claim_id"], verdict="unsupported", reason=reason,
                      counter=None, second_source=None)
        return {**claim, "verdict": "unsupported", "reason": reason}

    async def counter_page(self, claim: dict) -> Page | None:
        """An independent page: another site if possible, otherwise another page."""
        try:
            results = await self.find(quotes.keywords(claim["text"]))
        except (SearchError, BudgetExceeded):
            return None
        host = urlsplit(claim["url"]).hostname
        other = [r for r in results if r["url"] != claim["url"]]
        other.sort(key=lambda r: urlsplit(r["url"]).hostname == host)
        for result in other[:3]:
            page = await self.read(result["url"])
            if page and page.url != claim["url"] and quotes.related(
                    claim["text"], quotes.best_passage(claim["text"], page.text)):
                return page
        return None

    async def skeptic(self, payload: dict) -> dict:
        claim, page = dict(payload["claim"]), payload["page"]

        def verdict(v: str, reason: str, counter: dict | None = None, second: str | None = None) -> dict:
            claim.update(verdict=v, reason=reason, counter=counter, second_source=second)
            self.log.emit("claim_checked", claim_id=claim["claim_id"], verdict=v, reason=reason,
                          counter=counter, second_source=second)
            return {"claims": {claim["claim_id"]: claim}}

        if not quotes.quote_in(claim["quote"], page["text"]):
            return verdict("unsupported", "The quoted sentence is not on the source page.")
        counter = await self.counter_page(claim)
        # the claim and the address came from a web page too, so they are fenced like the passages
        prompt = (f"Claim:\n{prompts.fence(claim['text'])}\n\nSource passage, from:\n"
                  + prompts.fence(claim["url"] + "\n" + quotes.around(claim["quote"], page["text"])))
        second = counter.url if counter else None
        if counter:
            passage = quotes.best_passage(claim["text"], counter.text)
            prompt += "\n\nSecond page, from:\n" + prompts.fence(counter.url + "\n" + passage)
        try:
            j = await self.ask("skeptic", prompts.SKEPTIC, prompt, Judgement, 3000)
        except (LLMError, BudgetExceeded) as e:
            return verdict("unchecked", f"Could not be checked: {e}")
        if j.supports != "yes":
            return verdict("unsupported", j.reason, second=second)
        # a contradiction only counts if the sentence offered for it is really on that page
        if j.contradiction and counter and quotes.quote_in(j.contradicting_quote, counter.text):
            return verdict("disputed", j.reason,
                           {"url": counter.url, "title": counter.title, "quote": j.contradicting_quote}, second)
        return verdict("supported", j.reason, second=second)

    async def collect(self, state: GraphState) -> dict:
        return {}

    async def gate_rechecks(self, state: GraphState) -> dict:
        """Decide which failed claims go back for another search."""
        limits = self.settings.limits
        done = state.get("round", 0)
        if done >= limits.max_recheck_rounds or self.exhausted:
            return {"tasks": []}
        latest = [c for c in state.get("claims", {}).values()
                  if c["search_id"].startswith(f"s{done}-") and c["verdict"] in ("disputed", "unsupported")]
        latest.sort(key=lambda c: (c["verdict"] != "disputed", c["claim_id"]))
        picked = latest[: limits.max_rechecks_per_round]
        if not picked:
            return {"tasks": []}
        round_ = done + 1
        tasks = [{"search_id": f"s{round_}-{i}",
                  "sub_question": f"Settle this claim, which is {c['verdict']}: {c['text']}",
                  "query": quotes.keywords(c["text"]),
                  "mode": state["mode"],
                  "evidence_needed": f"A reliable source that confirms or corrects it. Checker: {c['reason']}",
                  "parent_claim": c["claim_id"],
                  "avoid_url": c["url"],
                  "known": [evidence_key(k["url"], k["quote"]) for k in state["claims"].values()]}
                 for i, c in enumerate(picked)]
        self.log.emit("recheck_started", round=round_, claim_ids=[c["claim_id"] for c in picked])
        return {"tasks": tasks, "round": round_}

    async def writer(self, state: GraphState) -> dict:
        claims = state.get("claims", {})
        checked = state["mode"] == "team"
        usable = {k: c for k, c in claims.items()
                  if (c["verdict"] == "supported" if checked else c["verdict"] != "unsupported")}
        disputed = {k: c for k, c in claims.items() if checked and c["verdict"] == "disputed"}
        self.budget.hold_usd = 0.0
        report = None
        problem = None
        self.log.emit("writing_started")
        if usable or disputed:
            listing = [{"id": k, "claim": c["text"], **({"status": c["verdict"]} if checked else {}),
                        "rechecks": c["parent_claim"], "source": c["url"],
                        **({"contradicted_by": c["counter"]["quote"]} if c["counter"] else {})}
                       for k, c in {**usable, **disputed}.items()]
            prompt = f"Question: {state['question']}\n\nClaims:\n" + prompts.fence(json.dumps(listing, indent=1))
            try:
                system = prompts.WRITER if checked else prompts.WRITER_UNCHECKED
                draft = await self.ask("writer", system, prompt, Report, WRITER_TOKENS)
                report = {**clean_report(draft, set(usable), set(disputed)), "by": "writer"}
                add_unmentioned_disputes(report, disputed)
            except (LLMError, BudgetExceeded) as e:
                self.log.emit("agent_failed", agent="writer", error=str(e))
                problem = "the writer could not run"
        if report is None:
            report = fallback_report(usable, disputed)
        self.finish(report, failed=not claims, problem=problem)
        return {}

    def finish(self, report: dict, failed: bool, problem: str | None = None) -> None:
        partial = replay(self.log.events)["partial_reason"] or problem
        report["partial"] = partial
        self.log.emit("report_ready", report=report)
        status = "partial" if partial else "failed" if failed else "complete"
        self.log.emit("run_finished", status=status)

    async def solo(self, question: str) -> None:
        """Baseline for the evaluation: one agent, the same search and reader, no team."""
        pages: dict[str, Page] = {}
        report = None
        claims: dict[str, dict] = {}
        try:
            q = await self.ask("single", prompts.SOLO_QUERIES, f"Question: {question}", Queries, 2000)
            for i, query in enumerate(q.queries[:3]):
                self.log.emit("search_started", search_id=f"s0-{i}", sub_question=question, query=query,
                              parent_claim=None)
                results = await self.find(query)
                self.log.emit("search_results", search_id=f"s0-{i}", results=results)
                for p in await self.read_some(results, self.settings.limits.pages_per_search):
                    pages[source_id(p.url)] = p
            body = "\n\n".join(
                f"source_id: {sid}\n" + prompts.fence(
                    f"{p.title}\n{quotes.best_passage(question, p.text, 7000)}")
                for sid, p in pages.items())
            out = await self.ask("single", prompts.SINGLE, f"Question: {question}\n\n{body}", SoloAnswer,
                                 WRITER_TOKENS)
            for c in out.claims:
                if c.source_id in pages:
                    claim = {"claim_id": c.claim_id, "search_id": "s0-0", "text": c.text, "quote": c.quote,
                             "source_id": c.source_id, "url": pages[c.source_id].url, "parent_claim": None}
                    self.log.emit("claim_proposed", **claim)
                    if quotes.quote_in(c.quote, pages[c.source_id].text):
                        claims[c.claim_id] = claim
                    else:
                        self.reject_quote(claim)
            report = {**clean_report(out.report, set(claims), set(claims)), "by": "writer"}
        except (SearchError, LLMError, BudgetExceeded) as e:
            self.log.emit("agent_failed", agent="single", error=str(e))
        self.finish(report or fallback_report({}, {}), failed=report is None)

    # ---- graph ------------------------------------------------------------

    def graph(self, checkpointer):
        g = StateGraph(GraphState)
        g.add_node("plan", self.plan)
        g.add_node("search", self.searcher)
        g.add_node("collect", self.collect)
        g.add_node("check", self.skeptic)
        g.add_node("gate", self.gate_rechecks)
        g.add_node("write", self.writer)

        def to_search(state):
            return [Send("search", t) for t in state.get("tasks", [])] or "write"

        def to_check(state):
            if state["mode"] != "team":
                return "write"
            pages = state.get("pages", {})
            return [Send("check", {"claim": c, "page": pages[c["source_id"]]})
                    for c in state.get("claims", {}).values() if c["verdict"] is None] or "gate"

        g.add_edge(START, "plan")
        g.add_conditional_edges("plan", to_search, ["search", "write"])
        g.add_edge("search", "collect")
        g.add_conditional_edges("collect", to_check, ["check", "gate", "write"])
        g.add_edge("check", "gate")
        g.add_conditional_edges("gate", to_search, ["search", "write"])
        g.add_edge("write", END)
        return g.compile(checkpointer=checkpointer)


def clean_report(draft: Report, supported: set[str], disputed: set[str]) -> dict:
    """Enforce the citation rules in code: drop any sentence that cites something it may not."""
    have_claims = bool(supported or disputed)

    def keep(sentences, allowed, may_be_bare=False):
        out = []
        for s in sentences:
            ids = [i for i in s.claim_ids if i in allowed]
            if len(ids) == len(s.claim_ids) and (ids or (may_be_bare and not have_claims)):
                out.append({"text": s.text, "claim_ids": ids})
        return out

    return {
        "short_answer": keep(draft.short_answer, supported, may_be_bare=True),
        "details": keep(draft.details, supported),
        "disagreements": keep(draft.disagreements, disputed | supported),
    }


def add_unmentioned_disputes(report: dict, disputed: dict) -> None:
    """A dispute is never hidden just because the writer left it out."""
    mentioned = {i for s in report["disagreements"] for i in s["claim_ids"]}
    for claim_id, c in disputed.items():
        if claim_id not in mentioned:
            report["disagreements"].append(
                {"text": f"Sources disagree on this: {c['text']}", "claim_ids": [claim_id]})


def fallback_report(usable: dict, disputed: dict) -> dict:
    """Built by code when the writer cannot run, so a stopped run still hands back what it has."""
    def line(c):
        return {"text": c["text"], "claim_ids": [c["claim_id"]]}

    short = [] if usable else [{"text": "The run could not establish an answer.", "claim_ids": []}]
    return {"short_answer": short, "details": [line(c) for c in usable.values()],
            "disagreements": [line(c) for c in disputed.values()], "by": "fallback"}


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


async def run_research(
    question: str,
    settings: Settings,
    llm: LLM,
    search: SearchProvider,
    reader: Reader,
    store: Store | None = None,
    run_id: str | None = None,
    mode: str = "team",
    checkpointer=None,
    log: EventLog | None = None,
) -> dict:
    """Start a run, or resume it when run_id already has a checkpoint. Returns the final state."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    log = log or EventLog(run_id or new_run_id(), store)
    before = replay(log.events)
    if log.events and before["status"] != "running":
        return before
    if log.events:
        question, mode = before["question"], before["mode"]
    else:
        log.emit("run_started", question=question, mode=mode, synthetic=llm.synthetic,
                 search=search.name, models=settings.models)
    used = before["usage"]
    spent = Usage(used["input_tokens"], used["output_tokens"], used["searches"], used["cost_usd"])
    budget = Budget(settings.budget, spent, before["elapsed"])
    writer_model = settings.models["writer"]
    held = "default" if "sonnet" in writer_model else writer_model
    budget.hold_usd = min(cost_of(settings, held, 8000, WRITER_TOKENS), settings.budget.max_usd / 3)
    run = Run(settings, llm, search, reader, log, budget)

    if mode == "single":
        budget.hold_usd = 0.0
        await run.solo(question)
        return replay(log.events)

    saver = checkpointer or InMemorySaver()
    graph = run.graph(saver)
    config = {"configurable": {"thread_id": log.run_id}, "recursion_limit": 50}
    saved = await graph.aget_state(config)
    start = None if saved.values else {"question": question, "mode": mode, "claims": {}, "pages": {}}
    await graph.ainvoke(start, config)
    return replay(log.events)
