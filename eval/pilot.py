"""Are the questions hard enough? Ask the model alone, with no search, before paying for the evaluation.

    python -m eval.pilot          # five questions, a few cents

If it gets them right from memory, every setup will score near the top and the comparison will show nothing:
replace those questions with ones that need recent, obscure or conflicting sources.
"""

from __future__ import annotations

import asyncio
import random
import sys

from crosscheck import runtime
from crosscheck.budget import Budget
from crosscheck.config import BudgetCfg, load_settings
from crosscheck.llm import AnthropicLLM
from crosscheck.schemas import Strict
from eval.judge import CORRECT, Correctness, ask_judge
from eval.run import load_questions


class Answer(Strict):
    answer: str


async def main() -> None:
    if not runtime.has_key():
        sys.exit("Set ANTHROPIC_API_KEY.")
    llm = AnthropicLLM(load_settings())
    budget = Budget(BudgetCfg(max_usd=0.5, max_tokens=200_000, max_seconds=600))
    ledger = runtime.Ledger()
    right = 0
    questions = random.Random(3).sample(load_questions(), 5)
    try:
        for q in questions:
            out, _ = await llm.complete("single", "Answer from memory, briefly.", q["question"], Answer, budget, 2000)
            grade = await ask_judge(llm, budget, CORRECT, f"Question: {q['question']}\\nReference: {q['answer']}"
                                    f"\\nAnswer: {out.answer}", Correctness)
            right += grade.grade == "correct"
            print(f"{q['id']} {grade.grade}: {out.answer[:150]}")
    finally:
        ledger.add("pilot", budget.spent.cost_usd)
    print(f"{right}/{len(questions)} right without searching, ${budget.spent.cost_usd:.3f}")


if __name__ == "__main__":
    asyncio.run(main())
