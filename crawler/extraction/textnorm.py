"""Text normalization used for matching, dedup and safe output.

Title normalization deliberately keeps every token that can distinguish one
edition of an event from another: years, edition numbers, regions and stage
words. Dropping them would merge "2025" and "2026" contests.
"""

from __future__ import annotations

import re
import unicodedata

_WS_RE = re.compile(r"[\s\u3000]+")
_PUNCT_MAP = str.maketrans(
    {
        "，": ",",
        "。": ".",
        "；": ";",
        "：": ":",
        "！": "!",
        "？": "?",
        "（": "(",
        "）": ")",
        "【": "[",
        "】": "]",
        "「": '"',
        "」": '"',
        "『": '"',
        "』": '"',
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "·": "-",
        "・": "-",
        "丶": "-",
        "｜": "|",
        "－": "-",
        "―": "-",
        "–": "-",
        "—": "-",
        "～": "~",
    }
)
_NOISE_DASH_RE = re.compile(r"(?<=\s)[-]{2,}(?=\s)|(?<=\s)[=]{2,}(?=\s)")
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_TOKEN_RE = re.compile(r"[a-z0-9]+|[㐀-䶿一-鿿]")


def nfkc(text: str) -> str:
    """Compatibility-fold: full-width to half-width, ligatures, circled numbers."""
    return unicodedata.normalize("NFKC", text or "")


def squash(text: str) -> str:
    """Single spaces, no control characters, no trailing punctuation drift."""
    folded = nfkc(text).translate(_PUNCT_MAP)
    folded = "".join(ch for ch in folded if ch == "\n" or (ch >= " " and ch != "\x7f"))
    folded = _WS_RE.sub(" ", folded)
    folded = _NOISE_DASH_RE.sub(" ", folded)
    return folded.strip(" \t\r\n")


def normalize_title(text: str) -> str:
    """Stable comparison key for a title. Case-folded, punctuation-light."""
    out = squash(text).lower()
    out = re.sub(r"[\",.!?;:]+", " ", out)
    out = re.sub(r"\s*-\s*", " ", out)
    out = _WS_RE.sub(" ", out).strip()
    return out[:300]


def compact(text: str) -> str:
    """Everything removed except letters, digits and CJK — for fuzzy compare."""
    return "".join(_TOKEN_RE.findall(nfkc(text).lower()))


def tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(nfkc(text).lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


def script_of(text: str) -> str:
    if has_cjk(text):
        return "zh"
    return "en" if re.search(r"[A-Za-z]", text or "") else "other"


def window(text: str, start: int, end: int, *, pad: int = 0, limit: int = 280) -> str:
    """A bounded verbatim quote around a match, for field evidence."""
    left = max(0, start - pad)
    right = min(len(text), end + pad)
    snippet = squash(text[left:right])
    if len(snippet) > limit:
        middle = (start - left + (end - left)) // 2
        start_at = max(0, min(middle - limit // 2, len(snippet) - limit))
        snippet = snippet[start_at : start_at + limit]
    return snippet.strip()


def year_context(text: str) -> list[int]:
    """Years mentioned anywhere in a document, newest first, used only as context."""
    found = {int(y) for y in re.findall(r"(?<!\d)(19[89]\d|20[0-4]\d)(?!\d)", text or "")}
    return sorted(found, reverse=True)


def strip_html_ws(text: str) -> str:
    return _WS_RE.sub(" ", text.replace("\xa0", " ")).strip()


__all__ = [
    "compact",
    "has_cjk",
    "jaccard",
    "nfkc",
    "normalize_title",
    "script_of",
    "squash",
    "strip_html_ws",
    "tokens",
    "window",
    "year_context",
]
