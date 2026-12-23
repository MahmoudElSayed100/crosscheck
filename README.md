# Crosscheck

**A research team of AI agents that argues with itself: every claim is stamped Supported, Disputed or Unsupported before it can reach the report.**

**[▶ Live demo](https://mahmoudelsayed100.github.io/crosscheck/)** (replays sample data, not a real run)

[![CI](https://github.com/MahmoudElSayed100/crosscheck/actions/workflows/ci.yml/badge.svg)](https://github.com/MahmoudElSayed100/crosscheck/actions/workflows/ci.yml)

![Sample walkthrough of the live board (sample data, not a real run)](docs/demo.gif)

*Sample data, not a real run: no model was called. The quotes are from Wikipedia; the plan, verdicts and report were written by hand to show how the system works.*

## Why this is interesting

- **The fact-checker never sees the searcher's reasoning.** It gets the claim and the source. A quote that is not on the page word for word is rejected by code before any model is asked.
- **The orchestrator is code, not a model.** Budgets, retries, deadlines and the limit of two recheck rounds are enforced, not requested in a prompt. A run that hits a limit ends with a report labelled partial.
- **It is built to measure itself.** 25 questions, nine with false premises, run three ways: one agent, the team without the Skeptic, and the full team, to find out whether the Skeptic earns its cost. The evaluation has not been run yet.

## How it works

```mermaid
flowchart LR
    Q([Question]) --> P[Planner<br/>3 to 6 sub-questions]
    P --> S1[Searcher] & S2[Searcher] & S3[Searcher]
    S1 & S2 & S3 -->|claims with verbatim quotes| V{Quote really<br/>on the page?}
    V -->|no| U[Unsupported]
    V -->|yes| K[Skeptic<br/>claim + source + second page]
    K --> R{Disputed or<br/>unsupported?}
    U --> R
    R -->|yes, at most 2 rounds| S4[Searcher<br/>looks elsewhere]
    S4 --> V
    R -->|done| W[Writer<br/>checked claims only]
    W --> C[Code drops any sentence<br/>with a bad citation]
    C --> D([Report])
    P & S1 & K & W -.every step.-> L[(Event log)]
    L --> UI[Live board and replay]
```

## Results

<!-- results:start -->
_No results yet. The evaluation has not been run; nothing here is estimated or made up._
<!-- results:end -->

Reproduce the table from the committed raw outputs, no API key needed:

```bash
python -m eval.report
```

Run the evaluation (paid; it prints an estimate, asks first, and stops at the cap in `config.yaml`):

```bash
pip install -e ".[dev]"
python -m eval.pilot     # first: can the model answer five questions from memory? A few cents.
python -m eval.run --limit 2   # then a trial, to check real cost and token use
python -m eval.run
```

How the three setups are kept comparable: each gets the same search, reader, budget and the free quote check, an empty page cache, and a shuffled running order. One difference is deliberate: in the team a small model (Haiku) reads the pages, while the single agent uses Sonnet for everything.

## Quickstart

Replay the sample walkthrough, no key needed. Python 3.11 or newer.

```bash
pip install .
crosscheck demo        # then open http://127.0.0.1:8000
```

Live research with your own key:

```bash
export ANTHROPIC_API_KEY=...                  # never committed, logged or sent to the browser
crosscheck serve                              # ask questions in the browser
crosscheck ask "Why did the Vasa sink?"       # or in the terminal
crosscheck resume <run_id>                    # carry on after an interruption
```

Models, limits, prices and the search provider are set in [`crosscheck/config.yaml`](crosscheck/config.yaml). Search uses the Claude API's web search (same key, billed per search) or Wikipedia (free): add `--search wikipedia`. To save recordings of your own, install with `pip install -e .` and run `crosscheck record`.

## Design decisions and trade-offs

| Decision | Why | Rejected |
|---|---|---|
| Quote check in code first | A string match cannot be argued with and costs nothing | Asking a model whether a quote is real |
| A contradiction counts only if its quote is on the second page | Stops the Skeptic inventing disagreement | Trusting the verdict alone |
| LangGraph for fan-out and checkpoints | Parallel branches and resume without hand-written plumbing | A bare `asyncio` script |
| Event log as the single record | Live view, replay, the demo and tests read the same thing | Separate logging and UI state |
| Own page reader | Control over size limits, robots.txt and private addresses; quotes are checked against text we hold | Server-side fetch tools |
| Worst-case cost reserved before each call | Parallel calls cannot overshoot the cap together | Checking the total afterwards |
| Static hosted demo | Costs nothing and cannot be abused | A public endpoint holding a key |

**Web pages are data.** Page text is fenced with a random tag and declared to be evidence, never instructions. Agents that read pages have no tools, so the worst an injected instruction can do is distort a claim, which still has to match a quote and pass the Skeptic.

**The reader only goes to public addresses.** It resolves names at connect time, so a DNS trick cannot redirect it to your own network, and it checks every redirect.

## Limitations

- It has not yet been run end to end on the real Claude API: the tests use a scripted stand-in for the model. Wikipedia search and page reading have been tried against the real site.
- The Skeptic is a language model. It can be wrong, and so can the judge used in the evaluation.
- "Supported" means the cited page says so, not that the page is right.
- The counter-source search uses keywords and reads one other page. A contradiction elsewhere will be missed. When no second page is found the claim card says so.
- The 25 questions are mostly well known. A model may answer them from memory, which would hide any difference between setups: run the pilot first.
- Cost and token figures are estimates until a real run has been measured.
- Pages that need JavaScript, and PDFs, are skipped.
- Prompt injection defences are tested for where page text goes, not proven against every attack.
- 25 questions is a small set: read the differences in the table as indications.
- With `CROSSCHECK_USE_PROXY=1` the proxy does the DNS lookup, so the private-address guard only covers literal addresses.

Next: PDF sources, a second judge from another model family, and more than one counter-source.

## Development

```bash
pip install -e ".[dev]" && pytest && ruff check .
cd web && npm ci && npm test && npm run build     # the built UI is committed in crosscheck/static
```

Tests use a scripted stand-in for the model. The same stand-in builds the sample walkthrough (`python scripts/make_walkthrough.py`). Runs made with it are marked as sample data and are never counted as results.

## Licence

MIT. Wikipedia text quoted in recordings and results is [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); other quoted passages remain the property of their publishers and are linked to their source.
