"""Run the three variants over the questions, judge them, and keep every raw output.

    python -m eval.run                 # about 75 real runs; prints the estimate and asks first
    python -m eval.run --limit 2       # a small trial

Finished (question, variant) pairs are skipped, so an interrupted batch can simply be run again.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import yaml

from crosscheck import runtime
from crosscheck.budget import Budget
from crosscheck.config import BudgetCfg, load_settings
from crosscheck.estimate import per_question
from crosscheck.events import EventLog, write_jsonl
from crosscheck.team import MODES
from eval.judge import judge_run

HERE = Path(__file__).parent
RAW = HERE / "results" / "raw"
JUDGE_PER_RUN_USD = 0.06


def load_questions() -> list[dict]:
    return yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))


def spent_so_far(raw: Path = RAW) -> float:
    total = 0.0
    for path in raw.glob("*.json"):
        record = json.loads(path.read_text())
        total += record["cost_usd"] + record["judge"]["judge_cost_usd"]
    return total


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variants", default=",".join(MODES))
    parser.add_argument("--search", default="wikipedia", choices=("wikipedia", "anthropic"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if not runtime.has_key():
        sys.exit("Set ANTHROPIC_API_KEY. `python -m eval.report` rebuilds the table from committed results without it.")
    settings = load_settings()
    questions = load_questions()[: args.limit]
    variants = args.variants.split(",")
    todo = [(q, v) for q in questions for v in variants if not (RAW / f"{q['id']}-{v}.json").exists()]
    estimate = sum(per_question(settings, v, args.search) + JUDGE_PER_RUN_USD for _, v in todo)
    already = spent_so_far()
    print(f"{len(todo)} runs to do with {args.search} search. Estimated ${estimate:.2f}. "
          f"Already spent ${already:.2f}. Hard cap ${settings.batch.max_usd:.2f}.")
    if not todo:
        return
    if not args.yes and input("Spend this? [y/N] ").strip().lower() != "y":
        sys.exit("cancelled")
    engine = runtime.Engine(settings, args.search)
    RAW.mkdir(parents=True, exist_ok=True)
    spent = already
    for q, variant in todo:
        judge_budget = Budget(BudgetCfg(max_usd=0.5, max_tokens=400_000, max_seconds=600))
        if spent + settings.budget.max_usd + judge_budget.limits.max_usd > settings.batch.max_usd:
            print("Stopping: the next run could pass the batch cap.")
            break
        name = f"{q['id']}-{variant}"
        log = EventLog(name)
        try:
            state = await engine.run(q["question"], log, variant)
            pages = {p.url: p.text for p in engine.reader.cache.values()}
            judged = await judge_run(engine.llm, judge_budget, state, q["answer"], pages)
        except Exception as e:  # keep the batch going; the pair is retried next time
            spent += judge_budget.spent.cost_usd + sum(e2.data.get("cost_usd", 0) for e2 in log.events)
            print(f"{name}: failed ({type(e).__name__}: {e})")
            continue
        cost = state["usage"]["cost_usd"]
        spent += cost + judged["judge_cost_usd"]
        write_jsonl(RAW / f"{name}.events.jsonl", log.events)
        record = {"id": q["id"], "variant": variant, "search": args.search, "status": state["status"],
                  "false_premise": q.get("false_premise", False), "cost_usd": cost,
                  "seconds": state["elapsed"], "judge": judged}
        (RAW / f"{name}.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        ok = sum(c["supported"] for c in judged["citations"])
        print(f"{name}: {state['status']}, {judged['grade']}, citations {ok}/{len(judged['citations'])}, "
              f"${cost:.3f}, {state['elapsed']:.0f}s (total ${spent:.2f})")
    print("Now run: python -m eval.report --write")


if __name__ == "__main__":
    asyncio.run(main())
