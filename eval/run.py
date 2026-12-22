"""Run the three variants over the questions, judge them, and keep every raw output.

    python -m eval.run                 # about 75 real runs; prints the estimate and asks first
    python -m eval.run --limit 2       # a small trial

Finished (question, variant) pairs are skipped, so an interrupted batch can simply be run again. A run whose
judging failed is kept and judged next time without paying for the research again.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from pathlib import Path

import yaml

from crosscheck import runtime
from crosscheck.budget import Budget
from crosscheck.config import BudgetCfg, load_settings
from crosscheck.estimate import per_question
from crosscheck.events import EventLog, read_jsonl, write_jsonl
from crosscheck.state import replay
from crosscheck.team import MODES, new_run_id
from eval.judge import judge_run

HERE = Path(__file__).parent
RAW = HERE / "results" / "raw"
JUDGE_PER_RUN_USD = 0.06


def load_questions() -> list[dict]:
    return yaml.safe_load((HERE / "questions.yaml").read_text(encoding="utf-8"))


async def evaluate(engine, q: dict, variant: str, args, ledger, raw: Path, pending: Path) -> dict | None:
    """Research (unless a finished run is waiting to be judged), then judge. Returns the saved record."""
    settings = engine.settings
    name = f"{q['id']}-{variant}"
    saved = pending / f"{name}.json"  # page texts and where the events are; not committed
    events_path = raw / f"{name}.events.jsonl"
    if not (saved.exists() and events_path.exists()):
        engine.reader.cache.clear()  # no setup gets pages another one already downloaded
        log = EventLog(f"{name}-{new_run_id()}")  # a new id, so no old checkpoint can be picked up
        try:
            state = await engine.run(q["question"], log, variant)
        finally:
            ledger.add(f"{name} run", replay(log.events)["usage"]["cost_usd"])
        if state["status"] in ("running", "failed"):
            print(f"{name}: run {state['status']}, not saved; it will be tried again")
            return None
        write_jsonl(events_path, log.events)
        cited = {c["url"] for c in state["claims"].values()}
        pages = {p.url: p.text for p in engine.reader.cache.values() if p.url in cited}
        saved.write_text(json.dumps({"pages": pages}), encoding="utf-8")
    state = replay(read_jsonl(events_path))
    pages = json.loads(saved.read_text(encoding="utf-8"))["pages"]
    budget = Budget(BudgetCfg(max_usd=0.5, max_tokens=400_000, max_seconds=600))
    try:
        judged = await judge_run(engine.llm, budget, state, q["answer"], pages)
    finally:
        ledger.add(f"{name} judge", budget.spent.cost_usd)
    record = {"id": q["id"], "variant": variant, "search": args.search, "status": state["status"],
              "false_premise": q.get("false_premise", False), "cost_usd": state["usage"]["cost_usd"],
              "seconds": state["elapsed"], "model_for_reading": settings.models[
                  "single" if variant == "single" else "searcher"], "judge": judged}
    (raw / f"{name}.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    saved.unlink()
    return record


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
    random.Random(1).shuffle(todo)  # so no setup is always first or last
    estimate = sum(per_question(settings, v, args.search) + JUDGE_PER_RUN_USD for _, v in todo)
    ledger = runtime.Ledger()
    print(f"{len(todo)} runs to do with {args.search} search. Estimated ${estimate:.2f}. "
          f"Already spent ${ledger.total():.2f}. Hard cap ${settings.batch.max_usd:.2f}.")
    if not todo:
        return
    if not args.yes and input("Spend this? [y/N] ").strip().lower() != "y":
        sys.exit("cancelled")
    engine = runtime.Engine(settings, args.search)
    RAW.mkdir(parents=True, exist_ok=True)
    pending = runtime.data_dir() / "eval-pending"
    pending.mkdir(exist_ok=True)
    for q, variant in todo:
        if ledger.total() + settings.budget.max_usd + 0.5 > settings.batch.max_usd:
            print("Stopping: the next run could pass the batch cap.")
            break
        name = f"{q['id']}-{variant}"
        try:
            record = await evaluate(engine, q, variant, args, ledger, RAW, pending)
        except Exception as e:  # keep the batch going; the pair is retried next time
            print(f"{name}: failed ({type(e).__name__}: {e})")
            continue
        if record:
            ok = sum(c["supported"] for c in record["judge"]["citations"])
            print(f"{name}: {record['status']}, {record['judge']['grade']}, citations "
                  f"{ok}/{len(record['judge']['citations'])}, ${record['cost_usd']:.3f}, {record['seconds']:.0f}s "
                  f"(total ${ledger.total():.2f})")
    print("Now run: python -m eval.report --write")


if __name__ == "__main__":
    asyncio.run(main())
