"""Checks done in code, before any model sees a claim."""

from __future__ import annotations

import re
import unicodedata

_PUNCT = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "})


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_PUNCT).lower()
    text = re.sub(r"\[\d+\]", "", text)
    return re.sub(r"\s+", " ", text).strip().strip(".\"'")


def quote_in(quote: str, page_text: str) -> bool:
    """True only if the quote appears on the page word for word (ignoring case, spacing and curly quotes)."""
    needle = normalise(quote)
    return len(needle) >= 20 and needle in normalise(page_text)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


def best_passage(query: str, text: str, size: int = 1800) -> str:
    """The window of `text` that shares the most words with `query`."""
    if len(text) <= size:
        return text
    wanted = _words(query)
    starts = range(0, len(text) - size // 2, size // 2)
    best = max(starts, key=lambda s: len(wanted & _words(text[s : s + size])))
    return text[best : best + size]


def _normalise_with_positions(text: str) -> tuple[str, list[int]]:
    """normalise() that remembers where each output character came from."""
    skip = {i for m in re.finditer(r"\[\d+\]", text) for i in range(*m.span())}
    out: list[str] = []
    positions: list[int] = []
    for i, ch in enumerate(text):
        if i in skip:
            continue
        for c in unicodedata.normalize("NFKC", ch).translate(_PUNCT).lower():
            if c.isspace():
                if not out or out[-1] == " ":
                    continue
                c = " "
            out.append(c)
            positions.append(i)
    return "".join(out), positions


def around(quote: str, text: str, size: int = 1800) -> str:
    """The part of the page surrounding a quote."""
    needle = normalise(quote)
    haystack, positions = _normalise_with_positions(text)
    at = haystack.find(needle) if needle else -1
    if at < 0:
        return best_passage(quote, text, size)
    first, last = positions[at], positions[at + len(needle) - 1] + 1
    start = max(0, first - size // 3)
    return text[start : max(start + size, last)]


_STOP = set("a an and are as at be been being but by can did do does for from had has have he her his how if in "
            "into is it its not of on only or she so than that the their them then there these they this those to "
            "was were what when where which who whom why will with would about after also because before between "
            "during more most other over some such under up very".split())


def keywords(claim: str, limit: int = 8) -> str:
    """A short search query from a claim: encyclopaedia search handles whole sentences badly."""
    words = re.findall(r"\d[\d,.]*\d|[\w'-]+", claim)  # keep 8,848.86 whole
    kept = [w.strip(".'-") for w in words if w.lower().strip(".'-") not in _STOP]
    kept = [w for w in kept if w]
    if len(kept) > limit:  # names and numbers carry the most, then the longest words
        ranked = sorted(range(len(kept)), key=lambda i: (not (kept[i][0].isupper() or kept[i][0].isdigit()),
                                                          -len(kept[i])))
        kept = [kept[i] for i in sorted(ranked[:limit])]
    return " ".join(kept)


def related(claim: str, passage: str) -> bool:
    """Cheap test that a page is about the same thing as the claim."""
    wanted = {w for w in _words(claim) if w not in _STOP}
    return len(wanted & _words(passage)) >= min(3, len(wanted))
