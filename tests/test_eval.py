import json

from crosscheck.budget import Budget
from crosscheck.events import read_jsonl
from crosscheck.fake import FakeLLM, FakeReader, FakeSearch
from crosscheck.runtime import RECORDINGS
from crosscheck.team import run_research
from eval.judge import Correctness, Support, judge_run
from eval.report import END, PENDING, START, chart, hand_check, summarise, table, with_table
from eval.run import load_questions


def test_there_are_25_questions_and_some_have_false_premises():
    questions = load_questions()
    assert len(questions) == len({q["id"] for q in questions}) == 25
    assert sum(q.get("false_premise", False) for q in questions) >= 5


async def test_judging_counts_an_invented_quote_as_unsupported(settings):
    llm = FakeLLM(settings, {
        Correctness: lambda p: Correctness(reason="r", grade="correct"),
        Support: lambda p: Support(reason="r", supported=True),
    })
    reader = FakeReader()
    state = await run_research("How tall is it?", settings, llm, FakeSearch(), reader, mode="no_skeptic")
    judged = await judge_run(llm, Budget(settings.budget), state, "330 m",
                             {u: t for u, t in reader.pages.items()})
    assert judged["citations"] and all(c["supported"] for c in judged["citations"])
    judged = await judge_run(llm, Budget(settings.budget), state, "330 m", {})
    assert not any(c["supported"] for c in judged["citations"])


def record(qid, variant, grade, supported):
    cite = {"sentence": "s", "url": "u", "quote": "q", "passage": "p", "supported": supported, "why": "w"}
    return {"id": qid, "variant": variant, "false_premise": qid == "q2", "cost_usd": 0.1, "seconds": 5,
            "judge": {"grade": grade, "citations": [cite], "judge_cost_usd": 0.01}}


def test_variants_are_compared_on_shared_questions_only():
    records = [record("q1", "single", "correct", True), record("q2", "single", "wrong", False),
               record("q1", "team", "correct", True)]
    summary = summarise(records)
    assert summary["single"]["n"] == summary["team"]["n"] == 1
    assert "100% (1/1)" in table(summary) and chart(summary).startswith("<svg")
    assert hand_check(records).count("Agree:") == 3


def test_with_no_results_the_table_says_so():
    assert table(summarise([])) == PENDING
    assert with_table(f"a\n{START}\nold\n{END}\nb", "new") == f"a\n{START}\nnew\n{END}\nb"


def test_every_hand_written_recording_says_it_is_a_sample():
    index = json.loads((RECORDINGS / "index.json").read_text())
    for entry in index:
        first = read_jsonl(RECORDINGS / f"{entry['run_id']}.jsonl")[0]
        if first.data["synthetic"]:
            assert entry["question"].startswith("Sample (not a real run)")
