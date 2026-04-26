"""Schedule 13D/13G fetch — queue requests via shared SEC daemon.

The daemon caches one JSON per CIK containing all 13D/13G filings for
that filer (up to 50 most recent), so each queued request yields many
filings.

Rule: never call SEC directly. All access goes through
`shared_utils.sec_client.fetch_from_cache_or_queue`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shared_utils.sec_client import (
    CacheLookup,
    fetch_from_cache_or_queue,
    iter_cached,
    load_cached,
)

from .seed_filers import SEED_FILERS, all_ciks


FILING_TYPE = "schedule-13d-13g"
PROJECT = "Y"


@dataclass(frozen=True)
class FetchStatus:
    queued: list[str]
    cached: list[str]
    cached_filings: int


def queue_seed_filers() -> FetchStatus:
    """Queue every seed filer; return summary of hits vs misses."""
    queued: list[str] = []
    cached: list[str] = []
    cached_filings = 0
    for cik, _name, _kind in SEED_FILERS:
        result: CacheLookup = fetch_from_cache_or_queue(
            cik, FILING_TYPE, project=PROJECT
        )
        if result.hit and result.path is not None:
            cached.append(cik)
            data = load_cached(result.path)
            cached_filings += len(data.get("filings", []))
        else:
            queued.append(cik)
    return FetchStatus(queued=queued, cached=cached, cached_filings=cached_filings)


def iter_cached_filings():
    """Yield (filer_cik, filing_dict) for every cached filing across all filers.

    filing_dict has keys: form, accession, date, primary, text.
    """
    for stem, payload in iter_cached(FILING_TYPE):
        if payload.get("miss"):
            continue
        filer_cik = payload.get("cik", stem.split("_")[0])
        for f in payload.get("filings", []):
            yield filer_cik, f


def cache_summary() -> dict:
    """Quick stats on what's currently cached."""
    by_filer: dict[str, int] = {}
    total_filings = 0
    misses = 0
    for stem, payload in iter_cached(FILING_TYPE):
        cik = payload.get("cik", stem.split("_")[0])
        if payload.get("miss"):
            misses += 1
            continue
        n = len(payload.get("filings", []))
        by_filer[cik] = n
        total_filings += n
    return {
        "filers_cached": len(by_filer),
        "total_filings": total_filings,
        "misses": misses,
        "by_filer": by_filer,
    }


if __name__ == "__main__":
    import json
    status = queue_seed_filers()
    summary = cache_summary()
    print(json.dumps({
        "queued_count": len(status.queued),
        "cached_filer_count": len(status.cached),
        "cached_filings_at_queue_time": status.cached_filings,
        "current_cache_summary": summary,
        "seed_pool_size": len(all_ciks()),
    }, indent=2))
