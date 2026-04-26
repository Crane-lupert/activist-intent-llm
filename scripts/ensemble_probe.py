"""50-filing 3-model ensemble probe.

Goal: measure cost-per-filing and disagreement distribution before
authorising a full-sample batch. Reads cost from the shared coord-level
`openrouter-usage.json` ledger by snapshotting before/after.

Outputs:
  data/day2_probe.json — per-filing ensemble results + aggregate stats
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json

from activist_intent_llm.classify import (
    DEFAULT_MODELS,
    classify_ensemble,
    ensemble_to_dict,
)
from activist_intent_llm.config import load_env
from activist_intent_llm.parse import extract_item4
from activist_intent_llm.sec_fetch import iter_cached_filings


N_TARGET = 50


def _read_usage() -> dict:
    coord = Path(os.environ["PORTFOLIO_COORD_ROOT"])
    p = coord / "openrouter-usage.json"
    if not p.exists():
        return {"total_usd": 0.0, "by_project": {}, "entries": []}
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    load_env()
    out_path = ROOT / "data" / "day2_probe.json"

    candidates = []
    for filer_cik, f in iter_cached_filings():
        form = (f.get("form") or "").upper()
        if not form.startswith("SC 13D"):
            continue
        r = extract_item4(f.get("text", ""))
        if not r.ok:
            continue
        candidates.append((filer_cik, f, r))
        if len(candidates) >= N_TARGET:
            break

    if not candidates:
        atomic_write_json(out_path, {"error": "no_parseable_filings"})
        print("no parseable 13D filings cached")
        return 1

    usage_before = _read_usage()
    cost_before = float(usage_before.get("total_usd", 0.0))
    proj_before = float(usage_before.get("by_project", {}).get("Y", 0.0))
    n_entries_before = len(usage_before.get("entries", []))

    t0 = time.monotonic()
    results = []
    for i, (filer_cik, f, r) in enumerate(candidates, start=1):
        ens = classify_ensemble(r.item4_text, models=DEFAULT_MODELS)
        results.append({
            "filer_cik": filer_cik,
            "form": f.get("form"),
            "accession": f.get("accession"),
            "filing_date": f.get("date"),
            "item4_chars": r.extracted_len,
            "ensemble": ensemble_to_dict(ens),
        })
        if i % 5 == 0:
            elapsed = time.monotonic() - t0
            print(f"  [{i}/{len(candidates)}] {elapsed:.1f}s elapsed", flush=True)

    elapsed_total = time.monotonic() - t0
    usage_after = _read_usage()
    cost_after = float(usage_after.get("total_usd", 0.0))
    proj_after = float(usage_after.get("by_project", {}).get("Y", 0.0))
    new_entries = usage_after.get("entries", [])[n_entries_before:]

    cost_delta = cost_after - cost_before
    proj_delta = proj_after - proj_before
    n_filings = len(results)
    # Use project-Y delta for per-filing cost — `total` includes other
    # projects' concurrent activity in the same window.
    cost_per_filing = (proj_delta / n_filings) if n_filings else 0.0

    # disagreement / label aggregates
    disagreements = [r["ensemble"]["disagreement"] for r in results]
    majority_labels = Counter(r["ensemble"]["majority_label"] for r in results)
    weighted_labels = Counter(r["ensemble"]["weighted_label"] for r in results)
    unanimous = sum(1 for d in disagreements if d == 0.0)
    high_disagreement = sum(1 for d in disagreements if d >= 0.6)

    cost_per_model = {
        m: sum(e.get("cost_usd", 0.0) for e in new_entries if e.get("model") == m)
        for m in DEFAULT_MODELS
    }
    tokens_per_model_in = {
        m: sum(e.get("tokens_in", 0) for e in new_entries if e.get("model") == m)
        for m in DEFAULT_MODELS
    }
    tokens_per_model_out = {
        m: sum(e.get("tokens_out", 0) for e in new_entries if e.get("model") == m)
        for m in DEFAULT_MODELS
    }

    summary = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "n_filings": n_filings,
        "models": list(DEFAULT_MODELS),
        "cost": {
            "delta_total_usd": round(cost_delta, 6),
            "delta_project_Y_usd": round(proj_delta, 6),
            "per_filing_usd": round(cost_per_filing, 6),
            "by_model_usd": {m: round(v, 6) for m, v in cost_per_model.items()},
            "tokens_in_by_model": tokens_per_model_in,
            "tokens_out_by_model": tokens_per_model_out,
            "n_api_calls": len(new_entries),
        },
        "labels": {
            "majority_label_dist": dict(majority_labels),
            "weighted_label_dist": dict(weighted_labels),
        },
        "disagreement": {
            "mean": round(sum(disagreements) / len(disagreements), 4) if disagreements else 0.0,
            "unanimous": unanimous,
            "high_ge_0_6": high_disagreement,
            "p25": round(sorted(disagreements)[len(disagreements)//4], 4) if disagreements else 0.0,
            "p50": round(sorted(disagreements)[len(disagreements)//2], 4) if disagreements else 0.0,
            "p75": round(sorted(disagreements)[(3*len(disagreements))//4], 4) if disagreements else 0.0,
        },
        "elapsed_sec": round(elapsed_total, 1),
        "results": results,
    }
    atomic_write_json(out_path, summary)

    # console summary
    print("\n=== probe summary ===")
    head = {k: v for k, v in summary.items() if k != "results"}
    print(json.dumps(head, indent=2))

    # full-sample projection (assume ~20K target sample)
    if cost_per_filing > 0:
        for n in (5_000, 10_000, 20_000):
            print(f"  projection @ {n:>6}: ${cost_per_filing * n:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
