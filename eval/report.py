"""Rebuild the results table and chart from the committed raw outputs. Needs no key.

python -m eval.report           # print the table
python -m eval.report --write   # also update the README, the chart and the hand-check sheet
python -m eval.report --check   # fail if the README disagrees with the raw outputs (used in CI)
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
RAW = ROOT / "eval" / "results" / "raw"
README = ROOT / "README.md"
CHART = ROOT / "docs" / "results.svg"
REVIEW = ROOT / "eval" / "results" / "hand_check.md"
START, END = "<!-- results:start -->", "<!-- results:end -->"
NAMES = {"single": "Single agent with search", "no_skeptic": "Team without the Skeptic", "team": "Full team"}
PENDING = "_No results yet. The evaluation has not been run; nothing here is estimated or made up._"


def load(raw: Path = RAW) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(raw.glob("*.json"))]


def summarise(records: list[dict]) -> dict[str, dict]:
    """Variants are compared only on questions that all of them finished."""
    by_variant = {v: {r["id"]: r for r in records if r["variant"] == v} for v in NAMES}
    by_variant = {v: rs for v, rs in by_variant.items() if rs}
    if not by_variant:
        return {}
    shared = set.intersection(*(set(rs) for rs in by_variant.values()))
    out = {}
    for variant, rs in by_variant.items():
        rows = [rs[i] for i in sorted(shared)]
        if not rows:
            continue
        cites = [c for r in rows for c in r["judge"]["citations"]]
        false = [r for r in rows if r["false_premise"]]
        out[variant] = {
            "n": len(rows),
            "correct": sum(r["judge"]["grade"] == "correct" for r in rows),
            "partly": sum(r["judge"]["grade"] == "partly" for r in rows),
            "stopped": sum(r.get("status", "complete") != "complete" for r in rows),
            "false_n": len(false),
            "false_correct": sum(r["judge"]["grade"] == "correct" for r in false),
            "citations": len(cites),
            "supported": sum(c["supported"] for c in cites),
            "cost": statistics.mean(r["cost_usd"] for r in rows),
            "seconds": statistics.median(r["seconds"] for r in rows),
        }
    return out


def percent(a: int, b: int) -> str:
    return f"{100 * a / b:.0f}% ({a}/{b})" if b else "n/a"


def table(summary: dict) -> str:
    if not summary:
        return PENDING
    lines = [
        "| Variant | Correct | Partly | False premises caught | Citations that support | Mean cost | Median time "
        "| Runs cut short |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for v, s in summary.items():
        lines.append(
            f"| {NAMES[v]} | {percent(s['correct'], s['n'])} | {s['partly']} | "
            f"{percent(s['false_correct'], s['false_n'])} | {percent(s['supported'], s['citations'])} | "
            f"${s['cost']:.3f} | {s['seconds']:.0f} s | {s['stopped']} |")
    return "\n".join(lines) + "\n\n![Correctness, citation support and cost by variant](docs/results.svg)"


def chart(summary: dict) -> str:
    colours = {"single": "#8a8578", "no_skeptic": "#b58324", "team": "#2643c7"}
    top_cost = max(s["cost"] for s in summary.values()) or 1
    panels = [
        ("Correct answers", lambda s: s["correct"] / s["n"], lambda s: f"{100 * s['correct'] / s['n']:.0f}%"),
        ("Citations that support", lambda s: s["supported"] / max(s["citations"], 1),
         lambda s: f"{100 * s['supported'] / max(s['citations'], 1):.0f}%"),
        ("Mean cost per question", lambda s: s["cost"] / top_cost, lambda s: f"${s['cost']:.3f}"),
    ]
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 260" font-family="system-ui,sans-serif">',
           '<rect width="720" height="260" fill="#fffefb"/>']
    for p, (title, height, label) in enumerate(panels):
        x0 = 20 + p * 235
        out.append(f'<text x="{x0}" y="24" font-size="14" font-weight="700" fill="#1c1b18">{title}</text>')
        for i, (v, s) in enumerate(summary.items()):
            h = 160 * height(s)
            x = x0 + i * 70
            out.append(f'<rect x="{x}" y="{210 - h:.1f}" width="54" height="{h:.1f}" rx="3" fill="{colours[v]}"/>')
            out.append(f'<text x="{x + 27}" y="{202 - h:.1f}" font-size="12" text-anchor="middle" '
                       f'fill="#1c1b18">{label(s)}</text>')
    for i, v in enumerate(summary):
        x = 20 + i * 220
        out.append(f'<rect x="{x}" y="232" width="12" height="12" fill="{colours[v]}"/>')
        out.append(f'<text x="{x + 18}" y="243" font-size="12" fill="#1c1b18">{NAMES[v]}</text>')
    return "".join(out) + "</svg>\n"


def hand_check(records: list[dict], n: int = 20) -> str:
    """A fixed random sample of judged citations for a person to read."""
    pool = [(r["id"], r["variant"], c) for r in records for c in r["judge"]["citations"]]
    sample = random.Random(7).sample(pool, min(n, len(pool)))
    lines = ["# Hand check of the judge", "",
             "For each item, read the passage and mark whether you agree with the judge (yes or no).", ""]
    for i, (qid, variant, c) in enumerate(sample, 1):
        lines += [f"## {i}. {qid}, {variant}", f"Sentence: {c['sentence']}", "", f"Source: {c['url']}", "",
                  "> " + c["passage"].replace("\n", "\n> "), "",
                  f"Judge says supported: **{'yes' if c['supported'] else 'no'}** ({c['why']})", "",
                  "Agree: ", ""]
    return "\n".join(lines)


def with_table(readme: str, body: str) -> str:
    head, rest = readme.split(START)
    _, tail = rest.split(END)
    return f"{head}{START}\n{body}\n{END}{tail}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    records = load()
    summary = summarise(records)
    body = table(summary)
    print(body)
    if args.check and README.exists() and with_table(README.read_text(encoding="utf-8"), body) != README.read_text(
            encoding="utf-8"):
        sys.exit("README results differ from eval/results/raw. Run: python -m eval.report --write")
    if args.write:
        README.write_text(with_table(README.read_text(encoding="utf-8"), body), encoding="utf-8")
        if summary:
            CHART.write_text(chart(summary), encoding="utf-8")
            if not REVIEW.exists():  # never overwrite someone's notes
                REVIEW.write_text(hand_check(records), encoding="utf-8")


if __name__ == "__main__":
    main()
