"""An LLM judge for the two quality measures. It is never told which variant wrote the answer."""

from __future__ import annotations

from typing import Literal

from crosscheck import quotes
from crosscheck.budget import Budget, BudgetExceeded
from crosscheck.prompts import DATA_RULE, fence
from crosscheck.schemas import Strict


class Correctness(Strict):
    reason: str
    grade: Literal["correct", "partly", "wrong"]


class Support(Strict):
    reason: str
    supported: bool


CORRECT = (
    "Grade an answer against a reference answer. "
    "'correct': it gives the facts in the reference and nothing that contradicts them; for a false premise it "
    "says the premise is wrong. "
    "'partly': some of the facts are missing or hedged. "
    "'wrong': it contradicts the reference, accepts a false premise, or does not answer. "
    + DATA_RULE
)
SUPPORT = (
    "Decide whether a passage from a web page supports a sentence that cites it. supported is true only if "
    "the passage itself states or directly implies everything the sentence asserts. " + DATA_RULE
)


def citations(state: dict) -> list[dict]:
    """Every (report sentence, cited claim) pair. Disagreement lines are not assertions, so they are left out."""
    report = state["report"] or {}
    return [
        {"sentence": s["text"], "claim_id": i, "url": state["claims"][i]["url"],
         "quote": state["claims"][i]["quote"]}
        for part in ("short_answer", "details")
        for s in report.get(part, [])
        for i in s["claim_ids"]
    ]


def answer_text(state: dict) -> str:
    report = state["report"] or {}
    return " ".join(s["text"] for part in ("short_answer", "details", "disagreements")
                    for s in report.get(part, []))


async def ask_judge(llm, budget: Budget, system: str, prompt: str, schema, attempts: int = 3):
    """One bad reply must not throw away a paid run."""
    for attempt in range(attempts):
        try:
            out, _ = await llm.complete("judge", system, prompt, schema, budget, 2000)
            return out
        except BudgetExceeded:
            raise
        except Exception:
            if attempt == attempts - 1:
                raise


async def judge_run(llm, budget: Budget, state: dict, reference: str, pages: dict[str, str]) -> dict:
    answer = answer_text(state)
    grade = "wrong"
    reason = "No answer was produced."
    if answer:
        out = await ask_judge(
            llm, budget, CORRECT,
            f"Question: {state['question']}\nReference: {reference}\nAnswer, built from web pages:\n{fence(answer)}",
            Correctness)
        grade, reason = out.grade, out.reason
    judged = []
    for c in citations(state):
        page = pages.get(c["url"], "")
        passage = quotes.around(c["quote"], page) if page else ""
        if not quotes.quote_in(c["quote"], page):
            judged.append({**c, "passage": passage, "supported": False, "why": "quote not on the page"})
            continue
        out = await ask_judge(
            llm, budget, SUPPORT, f"Sentence:\n{fence(c['sentence'])}\n\nPassage:\n{fence(passage)}", Support)
        judged.append({**c, "passage": passage, "supported": out.supported, "why": out.reason})
    return {"grade": grade, "grade_reason": reason, "citations": judged, "judge_cost_usd": budget.spent.cost_usd}
