"""Universe filters for the analysis pipeline.

The labeler critique on 2026-04-26 (notes/2026-04-26-13d-labeler-feedback.md)
reduced to a single architectural rule: stratify by filer type before any
aggregation. The default analysis universe excludes filers that are not
financial firms (activist hedge funds + passive index managers); ordinary
corporations filing 13D for M&A staging belong in an appendix table, not
the main result.

Currently the seed list has no `corporate` filers, so this filter is a
no-op for the in-flight pool — but keeping the filter explicit means
expansion (subject_cik harvest, manual additions) cannot accidentally
inject corporate filers into the headline tables.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from .chains import FilingRecord, ResolvedFiling
from .seed_filers import FINANCIAL_FIRM_TYPES, filer_type_for


@dataclass
class FilterAudit:
    n_input: int
    n_kept: int
    n_dropped: int
    drop_reason_counts: dict[str, int]


def is_financial_firm_record(rec: FilingRecord | ResolvedFiling) -> bool:
    """Accept either a raw FilingRecord or a chain-resolved wrapper."""
    if isinstance(rec, ResolvedFiling):
        return rec.record.filer_type in FINANCIAL_FIRM_TYPES
    return rec.filer_type in FINANCIAL_FIRM_TYPES


def filter_to_financial_firms(
    rows: Iterable[FilingRecord] | Iterable[ResolvedFiling],
) -> tuple[list, FilterAudit]:
    """Return (kept_rows, audit). Default analysis path runs through this.

    Audit reports drop counts by filer_type so that the paper can disclose
    "X% of fetched filings dropped due to non-financial-firm filer".
    """
    kept: list = []
    drop_reasons: Counter = Counter()
    n_input = 0
    for r in rows:
        n_input += 1
        if is_financial_firm_record(r):
            kept.append(r)
        else:
            ft = (r.record.filer_type if isinstance(r, ResolvedFiling) else r.filer_type)
            drop_reasons[ft] += 1
    return kept, FilterAudit(
        n_input=n_input,
        n_kept=len(kept),
        n_dropped=n_input - len(kept),
        drop_reason_counts=dict(drop_reasons),
    )


def split_by_filer_type(
    rows: Iterable[FilingRecord] | Iterable[ResolvedFiling],
) -> dict[str, list]:
    """For appendix / diagnostics: full breakdown without dropping anything."""
    out: dict[str, list] = {}
    for r in rows:
        ft = (r.record.filer_type if isinstance(r, ResolvedFiling) else r.filer_type)
        out.setdefault(ft, []).append(r)
    return out
