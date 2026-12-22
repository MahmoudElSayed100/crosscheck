"""Command line: demo, serve, ask, resume, record, export."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from crosscheck import runtime
from crosscheck.config import load_settings
from crosscheck.estimate import per_question
from crosscheck.events import EventLog, Store, write_jsonl
from crosscheck.state import replay
from crosscheck.team import MODES, new_run_id


def describe(event) -> str:
    d = event.data
    detail = {
        "plan_ready": lambda: " | ".join(s["question"] for s in d["sub_questions"]),
        "search_started": lambda: d["query"],
        "page_read": lambda: d["url"],
        "page_failed": lambda: f"{d['url']}: {d['error']}",
        "claim_proposed": lambda: d["text"],
        "claim_checked": lambda: f"{d['verdict'].upper()}: {d['reason']}",
        "agent_failed": lambda: f"{d['agent']}: {d['error']}",
        "run_finished": lambda: d["status"],
    }.get(event.type)
    return f"{event.t:7.1f}s  {event.type:<17} {detail() if detail else ''}"


async def follow(task: asyncio.Task, log: EventLog) -> dict:
    shown = 0
    while True:
        changed = log.changed
        for event in log.events[shown:]:
            if event.type != "usage":
                print(describe(event)[:200])
        shown = len(log.events)
        if task.done():
            return task.result()
        await asyncio.wait({task, asyncio.ensure_future(changed.wait())}, return_when=asyncio.FIRST_COMPLETED)


def print_report(state: dict) -> None:
    report = state["report"] or {}
    print(f"\n== {state['question']} ==")
    if report.get("partial"):
        print(f"PARTIAL REPORT: {report['partial']}")
    for part in ("short_answer", "details", "disagreements"):
        if report.get(part):
            print(f"\n{part.replace('_', ' ').title()}")
        for s in report.get(part, []):
            urls = sorted({state["claims"][i]["url"] for i in s["claim_ids"]})
            print(f"- {s['text']}  {' '.join(urls)}")
    print(f"\ncost ${state['usage']['cost_usd']:.3f}, {state['elapsed']:.0f}s, run id {state['run_id']}")


def require_key() -> None:
    if not runtime.has_key():
        sys.exit("Set ANTHROPIC_API_KEY for live runs. `crosscheck demo` replays recorded runs without it.")


async def ask(args, settings) -> None:
    require_key()
    engine = runtime.Engine(settings, args.search)
    log = EventLog(getattr(args, "run_id", None) or new_run_id(), engine.store)
    if args.command == "resume" and not log.events:
        sys.exit("no such run")
    question = getattr(args, "question", None) or replay(log.events)["question"]
    print(f"run id {log.run_id}   estimated cost about "
          f"${per_question(settings, args.mode, engine.search.name):.2f}, "
          f"hard cap ${settings.budget.max_usd:.2f}")
    task = asyncio.create_task(engine.run(question, log, args.mode))
    print_report(await follow(task, log))


async def record(args, settings) -> None:
    """Run each question for real and save its event log for the replay demo."""
    require_key()
    questions = [q.strip() for q in Path(args.questions).read_text(encoding="utf-8").splitlines()
                 if q.strip() and not q.startswith("#")]
    engine = runtime.Engine(settings, args.search)
    out = Path(args.out) if args.out else runtime.recordings_dir()
    out.mkdir(parents=True, exist_ok=True)
    index_path = out / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else []
    done = {r["question"] for r in index}
    questions = [q for q in questions if q not in done]  # never pay twice for the same recording
    estimate = len(questions) * per_question(settings, "team", engine.search.name)
    ledger = runtime.Ledger()
    print(f"{len(questions)} runs to record in {out}, estimated ${estimate:.2f}. "
          f"Already spent ${ledger.total():.2f} of the ${settings.batch.max_usd:.2f} cap.")
    if not questions:
        return
    if not args.yes and input("Spend this? [y/N] ").strip().lower() != "y":
        sys.exit("cancelled")
    for question in questions:
        if ledger.total() + settings.budget.max_usd > settings.batch.max_usd:
            print("batch cap reached, stopping")
            break
        log = EventLog(new_run_id(), engine.store)
        task = asyncio.create_task(engine.run(question, log))
        try:
            state = await follow(task, log)
        finally:
            ledger.add(f"record {log.run_id}", replay(log.events)["usage"]["cost_usd"])
        if state["status"] == "failed":
            print(f"failed, not added to the demo: {question}")
            continue
        write_jsonl(out / f"{log.run_id}.jsonl", log.events)
        verdicts = [c["verdict"] for c in state["claims"].values()]
        index.append({"run_id": log.run_id, "question": question, "status": state["status"],
                      "claims": len(verdicts), "disputed": verdicts.count("disputed"),
                      "unsupported": verdicts.count("unsupported"),
                      "cost_usd": round(state["usage"]["cost_usd"], 4), "seconds": round(state["elapsed"])})
        index_path.write_text(json.dumps(index, indent=2) + "\n")
        print_report(state)
    print(f"\nrecorded to {out}, total spent so far ${ledger.total():.2f}")


def serve(args, settings) -> None:
    import uvicorn

    from crosscheck.server import create_app

    hosts = None if args.host in ("127.0.0.1", "localhost") else ["*"]
    if hosts and args.command == "serve" and runtime.has_key():
        print("WARNING: anyone who can reach this address can start runs that spend your API credit. "
              "Each run is capped, the total is not.")
    app = create_app(settings, allow_live=args.command == "serve", hosts=hosts)
    print(f"Crosscheck on http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="crosscheck", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "serve"):
        p = sub.add_parser(name, help="replay recorded runs" if name == "demo" else "UI with live runs")
        p.add_argument("--host", default="127.0.0.1")
        p.add_argument("--port", type=int, default=8000)
    for name in ("ask", "resume"):
        p = sub.add_parser(name)
        p.add_argument("question" if name == "ask" else "run_id")
        p.add_argument("--mode", choices=MODES, default="team")
        p.add_argument("--search", choices=("anthropic", "wikipedia"))
    p = sub.add_parser("record", help="run questions for real and save them as recordings")
    p.add_argument("questions", nargs="?", default="scripts/demo_questions.txt")
    p.add_argument("--search", choices=("anthropic", "wikipedia"))
    p.add_argument("--yes", action="store_true", help="do not ask before spending")
    p.add_argument("--out", help="folder for recordings (default: crosscheck/recordings)")
    p = sub.add_parser("export", help="write a stored run's event log to a file")
    p.add_argument("run_id")
    p.add_argument("path")
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.command in ("demo", "serve"):
        serve(args, settings)
    elif args.command in ("ask", "resume"):
        asyncio.run(ask(args, settings))
    elif args.command == "record":
        asyncio.run(record(args, settings))
    else:
        events = Store(runtime.data_dir() / "runs.sqlite").load(args.run_id)
        if not events:
            sys.exit("no such run")
        write_jsonl(args.path, events)
