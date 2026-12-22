"""Write the fixture shared by the Python and TypeScript reducers. Made with the test double, not a real run."""

import asyncio
import json
from pathlib import Path

from crosscheck.config import load_settings
from crosscheck.events import EventLog, write_jsonl
from crosscheck.fake import FakeLLM, FakeReader, FakeSearch
from crosscheck.schemas import Findings, FoundClaim, Judgement
from crosscheck.team import run_research

OUT = Path(__file__).parent.parent / "web" / "test"
FACT = "The tower is 330 metres tall according to its operator."
OLD = "The tower is 312 metres tall according to an older guide."
BUILT = "The tower was completed in 1889 for a world fair."
WRONG = "The tower is 900 metres tall according to its operator."


def findings(prompt):
    sid = prompt.split("source_id: ")[1].split()[0]
    text = WRONG if "part 1" in prompt else BUILT if "part 2" in prompt else FACT
    return Findings(claims=[FoundClaim(text=text, source_id=sid, quote=text)])


def judge(prompt):
    against = OLD in prompt and f"\n{FACT}\n</data-" in prompt
    return Judgement(reason="Read from the passage.", supports="yes", contradiction=against,
                     contradicting_quote=OLD if against else "")


async def main():
    settings = load_settings()
    settings.limits.pages_per_search = 1
    reader = FakeReader({"https://a.test/tower": FACT + "\n" + BUILT + "\n" + "padding " * 40,
                         "https://b.test/tower": OLD + "\n" + "padding " * 40})
    log = EventLog("fixture")
    state = await run_research("How tall is the tower?", settings,
                               FakeLLM(settings, {Findings: findings, Judgement: judge}),
                               FakeSearch(), reader, log=log)
    write_jsonl(OUT / "fixture.jsonl", log.events)
    (OUT / "fixture.state.json").write_text(json.dumps(state, indent=1) + "\n")
    print({c["verdict"] for c in state["claims"].values()}, len(log.events))


asyncio.run(main())
