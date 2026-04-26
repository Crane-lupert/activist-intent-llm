"""Group 13D/13G filings into (filer, issuer) chains and resolve Item 4
inheritance for amendments that don't restate Item 4.

Chain key: (filer_cik, issuer_name_norm). CUSIP would be more reliable
but extraction is 96% — name normalisation is 86%, so we fall back to
CUSIP when the name is missing.

Inheritance rule: if an amendment has no extractable Item 4 body but a
prior filing (same chain, earlier date) does, copy that body and tag
`item4_inherited=True`. This treats "no change in purpose" amendments
as carrying the most recent stated purpose. The intent label is then
re-applied at classify time to the inherited text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .metadata import FilingMetadata, extract_metadata
from .parse import ParseResult, extract_item4
from .sec_fetch import iter_cached_filings
from .seed_filers import filer_type_for


@dataclass
class FilingRecord:
    filer_cik: str
    form: str
    accession: str
    filing_date: str
    metadata: FilingMetadata
    parse: ParseResult
    filer_type: str = "unknown"  # activist | passive | corporate | unknown


def collect_records() -> list[FilingRecord]:
    out: list[FilingRecord] = []
    for filer_cik, f in iter_cached_filings():
        form = (f.get("form") or "").upper()
        text = f.get("text", "")
        md = extract_metadata(text, form_type=form)
        pr = extract_item4(text)
        out.append(FilingRecord(
            filer_cik=str(filer_cik),
            form=form,
            accession=f.get("accession", ""),
            filing_date=f.get("date", ""),
            metadata=md,
            parse=pr,
            filer_type=filer_type_for(filer_cik),
        ))
    return out


def _chain_key(rec: FilingRecord) -> tuple[str, str]:
    """Prefer issuer_name_norm; fall back to CUSIP. Empty key → unmatchable."""
    name = rec.metadata.issuer_name_norm
    if name:
        return (rec.filer_cik, name)
    cusip = rec.metadata.cusip or ""
    return (rec.filer_cik, f"cusip:{cusip}") if cusip else (rec.filer_cik, "")


@dataclass
class ResolvedFiling:
    record: FilingRecord
    item4_text: str
    item4_inherited: bool  # True if body copied from a prior filing in chain
    inherited_from_accession: str | None


def resolve_chains(records: Iterable[FilingRecord]) -> list[ResolvedFiling]:
    """Walk filings in (chain, date) order; carry forward most recent
    successful Item 4 body to amendments that lack one."""
    by_chain: dict[tuple[str, str], list[FilingRecord]] = {}
    for r in records:
        key = _chain_key(r)
        if not key[1]:  # un-grouped → standalone, no inheritance possible
            by_chain.setdefault(("__orphan__", r.accession), []).append(r)
            continue
        by_chain.setdefault(key, []).append(r)

    resolved: list[ResolvedFiling] = []
    for key, members in by_chain.items():
        members.sort(key=lambda r: (r.filing_date or "", r.accession))
        last_text = ""
        last_acc = None
        for m in members:
            if m.parse.ok:
                resolved.append(ResolvedFiling(
                    record=m,
                    item4_text=m.parse.item4_text,
                    item4_inherited=False,
                    inherited_from_accession=None,
                ))
                last_text = m.parse.item4_text
                last_acc = m.accession
            else:
                if last_text:
                    resolved.append(ResolvedFiling(
                        record=m,
                        item4_text=last_text,
                        item4_inherited=True,
                        inherited_from_accession=last_acc,
                    ))
                else:
                    resolved.append(ResolvedFiling(
                        record=m,
                        item4_text="",
                        item4_inherited=False,
                        inherited_from_accession=None,
                    ))
    return resolved


def chain_summary(resolved: list[ResolvedFiling]) -> dict:
    n = len(resolved)
    with_text = sum(1 for r in resolved if r.item4_text)
    inherited = sum(1 for r in resolved if r.item4_inherited)
    chains: dict[tuple[str, str], int] = {}
    for r in resolved:
        k = _chain_key(r.record)
        chains[k] = chains.get(k, 0) + 1
    chain_sizes = sorted(chains.values(), reverse=True)
    by_form_with_text: dict[str, tuple[int, int]] = {}
    for r in resolved:
        form = r.record.form
        t, w = by_form_with_text.get(form, (0, 0))
        by_form_with_text[form] = (t + 1, w + (1 if r.item4_text else 0))
    return {
        "n_filings": n,
        "with_item4_text": with_text,
        "with_item4_rate": round(with_text / n, 4) if n else 0.0,
        "inherited_count": inherited,
        "n_chains": len(chains),
        "largest_chain": chain_sizes[0] if chain_sizes else 0,
        "by_form": {
            form: {"total": t, "with_text": w, "rate": round(w / t, 4) if t else 0.0}
            for form, (t, w) in by_form_with_text.items()
        },
    }
