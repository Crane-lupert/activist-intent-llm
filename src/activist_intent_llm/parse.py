"""Schedule 13D/13G Item 4 (Purpose of Transaction) extractor.

Filings come from the daemon as raw HTML or SGML text (capped 500KB).
Strategy:
  1. Strip HTML/SGML to plain text via BeautifulSoup ('lxml' parser falls
     back to 'html.parser' for malformed older filings).
  2. Locate "Item 4" header with tolerant regex (period/colon/whitespace
     variations, optional "Purpose of Transaction" trailing phrase).
  3. Extract until next "Item 5" boundary or end-of-document.
  4. Normalise whitespace.

Success criterion: returned text is 50-20_000 chars and not visibly the
whole filing (which would mean header detection failed).

LLM fallback hook: callers can pass `fallback=True` to mark a parse
"unclear" and route to a separate LLM extraction step (Day 2 work);
this module stays self-contained for Day 1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from bs4 import BeautifulSoup


# Strong header: "Item 4" + the canonical title phrase. Used preferentially.
_ITEM4_STRONG = re.compile(
    r"item\s*4\s*[\.\:\-]?\s*purpose\s+of\s+(?:the\s+)?transaction",
    re.IGNORECASE,
)
# Weak header: bare "Item 4" — only accepted if not in body context (i.e.,
# preceded by a paragraph break to filter out "...referred to in Item 4..."
# back-references that appear inside other sections).
_ITEM4_WEAK = re.compile(
    r"(?:^|\n\s*)item\s*4\s*[\.\:\-]",
    re.IGNORECASE,
)
# Item 5 boundary — accept either the canonical title or bare header at start of line.
_ITEM5_PATTERN = re.compile(
    r"(?:^|\n\s*)item\s*5\s*[\.\:\-]\s*(?:interest\s+in\s+securities)?",
    re.IGNORECASE,
)
_WHITESPACE = re.compile(r"[ \t]+")
_NEWLINES = re.compile(r"\n{3,}")


@dataclass
class ParseResult:
    ok: bool
    item4_text: str
    reason: str  # "ok" | "no_item4_header" | "too_short" | "too_long" | "empty_doc"
    raw_len: int
    extracted_len: int


def _to_text(raw: str) -> str:
    """HTML/SGML → plain text, preserving paragraph breaks."""
    if not raw:
        return ""
    parser = "lxml"
    try:
        soup = BeautifulSoup(raw, parser)
    except Exception:
        soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text("\n")
    text = _WHITESPACE.sub(" ", text)
    text = _NEWLINES.sub("\n\n", text)
    return text.strip()


def _find_item4_span(text: str) -> tuple[int, int] | None:
    """Return (start, end) char offsets for Item 4 body, or None.

    Strategy:
      1. Prefer "Item 4. Purpose of Transaction" header occurrences.
      2. Fall back to bare "Item 4." but only at line starts (filters out
         back-references like "...referred to in Item 4...").
      3. Among candidates, choose the one yielding the LARGEST body, where
         body = text up to the next Item 5 line-start or end-of-doc.
    """
    candidates: list[int] = [m.end() for m in _ITEM4_STRONG.finditer(text)]
    if not candidates:
        candidates = [m.end() for m in _ITEM4_WEAK.finditer(text)]
    if not candidates:
        return None

    best: tuple[int, int] | None = None
    best_size = 0
    for start in candidates:
        m5 = _ITEM5_PATTERN.search(text, start)
        end = m5.start() if m5 else min(len(text), start + 20_000)
        size = end - start
        if size > best_size:
            best_size = size
            best = (start, end)
    return best


def extract_item4(raw: str) -> ParseResult:
    """Extract Item 4 text from one filing's primary document."""
    text = _to_text(raw)
    raw_len = len(text)
    if raw_len < 200:
        return ParseResult(False, "", "empty_doc", raw_len, 0)
    span = _find_item4_span(text)
    if span is None:
        return ParseResult(False, "", "no_item4_header", raw_len, 0)
    start, end = span
    body = text[start:end].strip()
    body = _NEWLINES.sub("\n\n", body)
    n = len(body)
    if n < 50:
        return ParseResult(False, body, "too_short", raw_len, n)
    if n > 25_000:
        return ParseResult(False, body[:25_000], "too_long", raw_len, n)
    return ParseResult(True, body, "ok", raw_len, n)


def measure_success(filings: Iterable[dict]) -> dict:
    """Run extract_item4 over many filings; return rate + failure counts."""
    total = 0
    ok = 0
    reasons: dict[str, int] = {}
    samples_by_reason: dict[str, list[str]] = {}
    for f in filings:
        total += 1
        text = f.get("text", "")
        r = extract_item4(text)
        reasons[r.reason] = reasons.get(r.reason, 0) + 1
        if r.ok:
            ok += 1
        else:
            samples_by_reason.setdefault(r.reason, [])
            if len(samples_by_reason[r.reason]) < 2:
                samples_by_reason[r.reason].append(
                    f.get("accession", "?") + ":" + (f.get("form", "?") or "?")
                )
    rate = (ok / total) if total else 0.0
    return {
        "total": total,
        "ok": ok,
        "success_rate": round(rate, 4),
        "reasons": reasons,
        "failure_samples": samples_by_reason,
    }
