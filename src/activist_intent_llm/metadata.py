"""Cover-page metadata extraction for Schedule 13D/13G filings.

Returns per-filing identifiers needed for chain construction + downstream
CAR joins:
  - issuer_name (normalised lowercase, alphanumeric only)
  - cusip       (9-char alphanumeric — needed for CAR lookup)
  - amendment_no (None for original; integer for amendments)
  - form_type   (echoes input)

Note: the SEC submission API does NOT expose subject_cik for 13D/G filer
queries — it must come from the cover page (issuer name) + a separate
CUSIP→CIK or name→ticker resolution at CAR time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parse import _to_text


_NAME_OF_ISSUER = re.compile(
    r"\(?\s*name\s+of\s+issuer\s*\)?",
    re.IGNORECASE,
)
_CUSIP_LABEL = re.compile(
    r"\(?\s*cusip\s+(?:no\.?|number)\s*\)?",
    re.IGNORECASE,
)
_CUSIP_VALUE = re.compile(r"\b([0-9A-Z]{6}[0-9A-Z]{2}[0-9A-Z])\b")
_AMENDMENT_NO = re.compile(
    r"amendment\s*no\.?\s*[\(\s]*(\d+)",
    re.IGNORECASE,
)


@dataclass
class FilingMetadata:
    issuer_name_raw: str
    issuer_name_norm: str
    cusip: str | None
    amendment_no: int | None
    form_type: str


def _normalise_name(name: str) -> str:
    """Lowercase + strip non-alphanum so 'Bath & Body Works, Inc.' matches
    'BATH AND BODY WORKS INC' and similar variants in chain grouping."""
    s = name.lower()
    s = re.sub(r"\s+(inc|corp|corporation|company|co|llc|lp|ltd|plc|holdings|group|sa|nv|ag)\.?\b", " ", s)
    s = re.sub(r"&", "and", s)
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


def _extract_issuer_name(text: str) -> str:
    """The issuer name precedes the '(Name of Issuer)' label in the cover page.

    Strategy: find the label, walk backwards through whitespace, take the
    line that immediately precedes it.
    """
    m = _NAME_OF_ISSUER.search(text)
    if not m:
        return ""
    before = text[:m.start()].rstrip()
    # last non-empty line up to ~120 chars
    parts = [p.strip() for p in before.splitlines() if p.strip()]
    if not parts:
        return ""
    candidate = parts[-1].strip(" ,")
    return candidate[:120]


def _extract_cusip(text: str) -> str | None:
    """CUSIP is a 9-char alphanumeric near a '(CUSIP Number)' label."""
    m = _CUSIP_LABEL.search(text)
    if not m:
        # try anywhere in first 5KB
        m2 = _CUSIP_VALUE.search(text[:5000])
        return m2.group(1) if m2 else None
    # walk backwards (or forwards) for a CUSIP-shaped token within 200 chars
    window_start = max(0, m.start() - 400)
    window_end = min(len(text), m.end() + 200)
    window = text[window_start:window_end]
    cands = _CUSIP_VALUE.findall(window)
    # filter out tokens that are obviously not CUSIPs (all digits + length-9
    # common in zip+phone — but CUSIPs can be all-digit too; keep them).
    if cands:
        return cands[-1]  # closest before the label
    return None


def _extract_amendment_no(text: str) -> int | None:
    m = _AMENDMENT_NO.search(text[:3000])
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def extract_metadata(raw_text: str, *, form_type: str = "") -> FilingMetadata:
    text = _to_text(raw_text)
    name = _extract_issuer_name(text)
    cusip = _extract_cusip(text)
    amend = _extract_amendment_no(text) if "/A" in form_type.upper() else None
    return FilingMetadata(
        issuer_name_raw=name,
        issuer_name_norm=_normalise_name(name),
        cusip=cusip,
        amendment_no=amend,
        form_type=form_type,
    )
