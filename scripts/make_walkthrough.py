"""Build the sample walkthrough shown in the demo. NOT a real run: no model is called.

The page sentences are real quotations from Wikipedia (CC BY-SA 4.0). The plan, claims, verdicts and report
are written by hand, then pushed through the real orchestrator so the screen shows how the pieces fit.
The event log is marked synthetic, and the app labels it as sample data.
"""

from __future__ import annotations

import asyncio
import json

from crosscheck.budget import Usage
from crosscheck.config import load_settings
from crosscheck.events import EventLog, write_jsonl
from crosscheck.fake import FakeLLM, FakeReader
from crosscheck.quotes import keywords
from crosscheck.runtime import RECORDINGS
from crosscheck.schemas import Findings, FoundClaim, Judgement, Plan, Report, Sentence, SubQuestion
from crosscheck.team import run_research

QUESTION = "How tall is Mount Everest, and is it really the tallest mountain?"
EVEREST = "https://en.wikipedia.org/wiki/Mount_Everest"
LIST = "https://en.wikipedia.org/wiki/List_of_highest_mountains_on_Earth"
MAUNA = "https://en.wikipedia.org/wiki/Mauna_Kea"

HEIGHT = ("Its height was most recently measured in 2020 through a joint survey by Nepalese and Chinese "
          "authorities as 8,848.86 m")
OLD = "In 2010, both sides agreed that the height of Everest is 8,848 m"
ABOVE = "Mount Everest is the highest mountain on Earth above sea level."
NEW = ("Given the large differences between multiple \"definitive\" measurements of Mount Everest, the height agreed "
       "by China and Nepal on 8 December 2020 8,848.86 m (29,031.7 ft) is used")
BASE = ("Given how much Mauna Kea protrudes from the Hawaiian Trough, some authorities have called it the "
        "tallest (as opposed to highest) mountain in the world, as measured from base to peak.")
PAGES = {EVEREST: "\n".join([HEIGHT, OLD, ABOVE]), LIST: NEW, MAUNA: BASE}
TITLES = {EVEREST: "Mount Everest", LIST: "List of highest mountains on Earth", MAUNA: "Mauna Kea"}

C_HEIGHT = "A 2020 joint survey by Nepal and China measured Everest at 8,848.86 m."
C_OLD = "China and Nepal agree that Everest is 8,848 m tall."
C_ABOVE = "Everest is the highest mountain on Earth above sea level."
C_TALL = "Everest is the tallest mountain in the world however you measure it."
C_NEW = "China and Nepal agreed on 8 December 2020 that Everest is 8,848.86 m tall."
C_BASE = "Measured from base to peak, some authorities call Mauna Kea the tallest mountain in the world."

# sub-question -> (search query, results, [(claim, quote)])
LANES = {
    "What is Everest's current official height?": (
        "Everest height latest survey", [EVEREST], [(C_HEIGHT, HEIGHT)]),
    "What figure have Nepal and China agreed on?": (
        "Everest height China Nepal agreement", [EVEREST], [(C_OLD, OLD)]),
    "Is the highest mountain also the tallest one?": (
        "tallest mountain base to peak", [EVEREST], [(C_ABOVE, ABOVE), (C_TALL, ABOVE)]),
}
# rechecks and second-source searches use keywords taken from the claim
FOLLOW_UPS = {keywords(claim): urls for claim, urls in {
    C_HEIGHT: [LIST], C_OLD: [LIST, EVEREST], C_ABOVE: [MAUNA], C_TALL: [MAUNA, EVEREST], C_BASE: [EVEREST],
}.items()}

VERDICTS = {
    C_HEIGHT: ("yes", "", "The passage gives the survey, its date and the figure."),
    C_OLD: ("yes", NEW, "The passage records a 2010 agreement, but a later source gives a newer agreed figure."),
    C_TALL: ("partly", "", "The source says highest above sea level, which is not tallest by any measure."),
    C_ABOVE: ("yes", "", "The source says exactly this."),
    C_NEW: ("yes", "", "The source states the December 2020 agreement and the figure."),
    C_BASE: ("yes", "", "The passage says this, and attributes it to some authorities."),
}


class Search:
    name = "scripted"

    async def search(self, query, budget):
        urls = next((v[1] for v in LANES.values() if v[0] == query), FOLLOW_UPS.get(query, []))
        return [{"url": u, "title": TITLES[u]} for u in urls], Usage()


class Reader(FakeReader):
    async def read(self, url):
        page = await super().read(url)
        page.title = TITLES[url]
        return page


def plan(prompt):
    return Plan(sub_questions=[SubQuestion(question=q, search_query=v[0], evidence_needed="A cited figure")
                               for q, v in LANES.items()])


def findings(prompt):
    sid = prompt.split("source_id: ")[1].split()[0]
    sub = next((q for q in LANES if q in prompt), None)
    if sub:
        found = LANES[sub][2]
    else:
        found = [(C_NEW, NEW)] if C_OLD in prompt else [(C_BASE, BASE)]
    return Findings(claims=[FoundClaim(text=t, source_id=sid, quote=q) for t, q in found])


def judge(prompt):
    claim = next(c for c in VERDICTS if f"\n{c}\n</data-" in prompt)
    supports, against, reason = VERDICTS[claim]
    return Judgement(reason=reason, supports=supports, contradiction=bool(against), contradicting_quote=against)


def report(prompt):
    listing = json.loads(prompt[prompt.index("[") : prompt.rindex("]") + 1])
    ids = {c["claim"]: c["id"] for c in listing}
    return Report(
        short_answer=[
            Sentence(text="Everest stands 8,848.86 m above sea level on the figure agreed in December 2020.",
                     claim_ids=[ids[C_HEIGHT], ids[C_NEW]]),
            Sentence(text="It is the highest mountain, but not necessarily the tallest: measured from base to peak, "
                          "some authorities give that title to Mauna Kea.", claim_ids=[ids[C_ABOVE], ids[C_BASE]]),
        ],
        details=[],
        disagreements=[Sentence(text="The sources give two agreed figures: 8,848 m from 2010 and 8,848.86 m "
                                     "from December 2020.", claim_ids=[ids[C_OLD], ids[C_NEW]])],
    )


async def main():
    settings = load_settings()
    settings.limits.pages_per_search = 1
    llm = FakeLLM(settings, {Plan: plan, Findings: findings, Judgement: judge, Report: report})
    log = EventLog("sample-everest")
    state = await run_research(QUESTION, settings, llm, Search(), Reader(dict(PAGES)), log=log)

    # No model ran, so there is no usage, cost or timing to show. Events are evenly spaced for playback.
    events = [e for e in log.events if e.type != "usage"]
    for seq, event in enumerate(events):
        event.seq, event.t = seq, round(seq * 0.8, 1)
    events[0].data.pop("models")
    write_jsonl(RECORDINGS / "sample-everest.jsonl", events)

    verdicts = [c["verdict"] for c in state["claims"].values()]
    index_path = RECORDINGS / "index.json"
    index = [r for r in json.loads(index_path.read_text()) if r["run_id"] != "sample-everest"]
    index.append({"run_id": "sample-everest", "question": f"Sample (not a real run): {QUESTION}",
                  "status": state["status"], "claims": len(verdicts), "disputed": verdicts.count("disputed"),
                  "unsupported": verdicts.count("unsupported"), "cost_usd": 0, "seconds": 0, "synthetic": True})
    index_path.write_text(json.dumps(index, indent=2) + "\n")
    print(state["status"], verdicts, len(events), state["report"]["by"], state["failures"])


asyncio.run(main())
