"""Day 1 sanity dry-run: parse 10 cached filings + 1-model intent label.

Writes results to `data/day1_dry_run.json` so the evening checkpoint can
quote concrete numbers.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json

from activist_intent_llm.classify import DEFAULT_MODELS, classify_one
from activist_intent_llm.config import load_env
from activist_intent_llm.parse import extract_item4
from activist_intent_llm.sec_fetch import iter_cached_filings

load_env()


N_TARGET = 10


def main() -> int:
    out_path = ROOT / "data" / "day1_dry_run.json"

    # Schedule 13D has "Item 4. Purpose of Transaction"; Schedule 13G's
    # Item 4 is "Ownership" — different schema. Sample 13D filings only.
    candidates = []
    for filer_cik, f in iter_cached_filings():
        form = (f.get("form") or "").upper()
        if not form.startswith("SC 13D"):
            continue
        text = f.get("text", "")
        r = extract_item4(text)
        if r.ok:
            candidates.append((filer_cik, f, r))
            if len(candidates) >= N_TARGET:
                break

    if not candidates:
        atomic_write_json(out_path, {"error": "no_parseable_filings"})
        print("no parseable filings cached yet")
        return 1

    results = []
    classify_errors = 0
    for filer_cik, f, r in candidates:
        entry = {
            "filer_cik": filer_cik,
            "form": f.get("form"),
            "accession": f.get("accession"),
            "filing_date": f.get("date"),
            "item4_chars": r.extracted_len,
            "item4_preview": r.item4_text[:300],
        }
        try:
            cls = classify_one(r.item4_text, model=DEFAULT_MODELS[0])
            entry["intent_label"] = cls.label
            entry["confidence"] = cls.confidence
            entry["rationale"] = cls.rationale
            entry["model"] = cls.model
        except Exception as e:
            classify_errors += 1
            entry["intent_label"] = None
            entry["error"] = f"{type(e).__name__}: {e}"
        results.append(entry)

    summary = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "n_attempted": len(candidates),
        "n_classified": sum(1 for e in results if e.get("intent_label")),
        "classify_errors": classify_errors,
        "model_used": DEFAULT_MODELS[0],
        "results": results,
    }
    atomic_write_json(out_path, summary)
    print(json.dumps(
        {k: v for k, v in summary.items() if k != "results"}, indent=2
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
