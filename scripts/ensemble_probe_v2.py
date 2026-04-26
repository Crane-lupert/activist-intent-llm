"""Stratified re-probe: 1 filing per (filer, issuer) chain to maximise
diversity, capped at N filings.

Includes chain-resolved Item 4 (so amendments without explicit Item 4
contribute their inherited body). Compares disagreement on:
  - SC 13D originals (parser-extracted)
  - SC 13D/A amendments (chain-inherited body)
  - SC 13G (different schema — should label pure_investment by definition)
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json

from activist_intent_llm.chains import collect_records, resolve_chains
from activist_intent_llm.classify import (
    DEFAULT_MODELS,
    classify_ensemble,
    ensemble_to_dict,
)
from activist_intent_llm.config import load_env


N_TARGET = 100
EXCLUDE_FORMS = {"SC 13G", "SC 13G/A"}  # 13G's Item 4 is "Ownership", not Purpose


def _read_usage() -> dict:
    """Defensively read coord usage ledger.

    Concurrent atomic_write_json from 4 agents (X, Y, F, alpha) sometimes
    leaves trailing duplicate `]\\n}` blocks (observed 2026-04-25). Use
    `raw_decode` to take the first valid JSON object and ignore trailing
    cruft so probes don't fail on a transient coord-level write race.
    """
    coord = Path(os.environ["PORTFOLIO_COORD_ROOT"])
    p = coord / "openrouter-usage.json"
    if not p.exists():
        return {"total_usd": 0.0, "by_project": {}, "entries": []}
    raw = p.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        obj, _idx = decoder.raw_decode(raw)
        return obj


def _stratified_sample(resolved, n_target: int):
    """Pick at most one filing per (filer, issuer) pair, prioritising
    originals over amendments (gold-standard text first), then by date desc."""
    by_chain: dict[tuple[str, str], list] = defaultdict(list)
    for rf in resolved:
        if not rf.item4_text:
            continue
        if rf.record.form in EXCLUDE_FORMS:
            continue
        key = (rf.record.filer_cik, rf.record.metadata.issuer_name_norm or "?")
        by_chain[key].append(rf)
    picks = []
    for key, members in by_chain.items():
        members.sort(
            key=lambda r: (
                0 if r.record.form == "SC 13D" else 1,  # original first
                -(int(r.record.filing_date.replace("-", "")) if r.record.filing_date else 0),
            )
        )
        picks.append(members[0])
    picks.sort(key=lambda r: r.record.filing_date or "", reverse=True)
    return picks[:n_target]


def main() -> int:
    load_env()
    out_path = ROOT / "data" / "day2_probe_v2.json"

    records = collect_records()
    resolved = resolve_chains(records)
    sample = _stratified_sample(resolved, N_TARGET)

    if not sample:
        atomic_write_json(out_path, {"error": "no_sample"})
        return 1

    usage_before = _read_usage()
    proj_before = float(usage_before.get("by_project", {}).get("Y", 0.0))
    n_entries_before = len(usage_before.get("entries", []))

    t0 = time.monotonic()
    out_results = []
    for i, rf in enumerate(sample, start=1):
        ens = classify_ensemble(rf.item4_text, models=DEFAULT_MODELS)
        out_results.append({
            "filer_cik": rf.record.filer_cik,
            "form": rf.record.form,
            "accession": rf.record.accession,
            "filing_date": rf.record.filing_date,
            "issuer_name": rf.record.metadata.issuer_name_raw,
            "cusip": rf.record.metadata.cusip,
            "item4_inherited": rf.item4_inherited,
            "ensemble": ensemble_to_dict(ens),
        })
        if i % 10 == 0:
            print(f"  [{i}/{len(sample)}] {time.monotonic()-t0:.1f}s", flush=True)

    elapsed_total = time.monotonic() - t0
    usage_after = _read_usage()
    proj_after = float(usage_after.get("by_project", {}).get("Y", 0.0))
    new_entries = usage_after.get("entries", [])[n_entries_before:]
    proj_delta = proj_after - proj_before
    n_filings = len(out_results)
    cost_per_filing = (proj_delta / n_filings) if n_filings else 0.0

    disagreements = [r["ensemble"]["disagreement"] for r in out_results]
    disagreements_sorted = sorted(disagreements)
    majority_labels = Counter(r["ensemble"]["majority_label"] for r in out_results)
    by_form_disagreement = defaultdict(list)
    for r in out_results:
        by_form_disagreement[r["form"]].append(r["ensemble"]["disagreement"])
    by_form_inherited_disagreement = defaultdict(list)
    for r in out_results:
        if r["item4_inherited"]:
            by_form_inherited_disagreement[r["form"]].append(r["ensemble"]["disagreement"])

    n_unanimous = sum(1 for d in disagreements if d == 0.0)
    n_high = sum(1 for d in disagreements if d >= 0.5)

    summary = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "n_filings": n_filings,
        "n_unique_filers": len({r["filer_cik"] for r in out_results}),
        "n_unique_issuers": len({r["issuer_name"] for r in out_results}),
        "n_inherited": sum(1 for r in out_results if r["item4_inherited"]),
        "models": list(DEFAULT_MODELS),
        "cost": {
            "delta_project_Y_usd": round(proj_delta, 6),
            "per_filing_usd": round(cost_per_filing, 6),
            "n_api_calls": len(new_entries),
        },
        "labels": {"majority_label_dist": dict(majority_labels)},
        "disagreement": {
            "mean": round(sum(disagreements) / len(disagreements), 4) if disagreements else 0.0,
            "unanimous_count": n_unanimous,
            "high_ge_0_5": n_high,
            "p25": round(disagreements_sorted[len(disagreements)//4], 4),
            "p50": round(disagreements_sorted[len(disagreements)//2], 4),
            "p75": round(disagreements_sorted[(3*len(disagreements))//4], 4),
            "by_form_mean": {
                form: round(sum(v) / len(v), 4) for form, v in by_form_disagreement.items()
            },
            "inherited_mean_by_form": {
                form: round(sum(v) / len(v), 4) for form, v in by_form_inherited_disagreement.items()
            },
        },
        "elapsed_sec": round(elapsed_total, 1),
        "results": out_results,
    }
    atomic_write_json(out_path, summary)

    head = {k: v for k, v in summary.items() if k != "results"}
    print("\n=== probe v2 summary ===")
    print(json.dumps(head, indent=2))
    if cost_per_filing > 0:
        for n in (1_500, 5_000, 10_000, 20_000):
            print(f"  projection @ {n:>6}: ${cost_per_filing * n:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
