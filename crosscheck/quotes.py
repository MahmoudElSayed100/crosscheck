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


def around(quote: str, text: str, size: int = 1800) -> str:
    """The part of the page surrounding a quote."""
    head = quote.strip()[:40].lower()
    at = text.lower().find(head)
    if at < 0:
        return best_passage(quote, text, size)
    start = max(0, at - size // 3)
    return text[start : start + size]
