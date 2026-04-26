"""Run FF3-adjusted CAR for every filing in data/full_ensemble.json.

Joins ensemble labels with target-stock returns; emits per-filing CAR rows
plus stratified summaries (filer_type, intent_label, label×filer_type).
Requires data/full_ensemble.json (Track B) to have completed.

Output:
  data/cars.json — per-filing CAR + cross-sectional aggregates
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json

from activist_intent_llm.event_study import (
    CARResult,
    compute_car,
    stratify_by_filer_type,
    stratify_by_label_x_filer_type,
)
from activist_intent_llm.metadata import _normalise_name


def _normalize_issuer_for_lookup(raw_issuer: str) -> str:
    return _normalise_name(raw_issuer or "")


def main(*, horizon_days: int = 60) -> int:
    ensemble_path = ROOT / "data" / "full_ensemble.json"
    if not ensemble_path.exists():
        print(f"missing {ensemble_path} — run full_ensemble.py first")
        return 1
    data = json.loads(ensemble_path.read_text(encoding="utf-8"))
    if data.get("in_progress"):
        print(f"full_ensemble still in progress: {data.get('n_done')}/{data.get('n_total')}")
        return 1

    rows = data["results"]
    print(f"computing CAR(horizon={horizon_days}d) for {len(rows)} filings...", flush=True)

    cars: list[CARResult] = []
    skipped: list[dict] = []
    t0 = time.monotonic()
    for i, r in enumerate(rows, start=1):
        issuer_norm = _normalize_issuer_for_lookup(r.get("issuer_name", ""))
        try:
            car = compute_car(
                issuer_norm,
                r["filing_date"],
                horizon_days=horizon_days,
                filer_cik=r.get("filer_cik", ""),
                filer_type=r.get("filer_type", "unknown"),
                intent_label=r["ensemble"]["majority_label"],
                target_cik="",
            )
            cars.append(car)
        except Exception as e:
            skipped.append({
                "accession": r.get("accession"),
                "issuer": r.get("issuer_name"),
                "issuer_norm": issuer_norm,
                "filing_date": r.get("filing_date"),
                "reason": f"{type(e).__name__}: {e}",
            })
        if i % 25 == 0 or i == len(rows):
            elapsed = time.monotonic() - t0
            print(f"  [{i}/{len(rows)}] {elapsed:.1f}s | computed={len(cars)} skipped={len(skipped)}", flush=True)

    by_filer = stratify_by_filer_type(cars)
    by_label_filer = stratify_by_label_x_filer_type(cars)

    summary = {
        "horizon_days": horizon_days,
        "n_input": len(rows),
        "n_computed": len(cars),
        "n_skipped": len(skipped),
        "skip_reasons": _top_skip_reasons(skipped),
        "by_filer_type": {
            k: {"n": v.n, "car_mean": round(v.car_mean, 5), "car_std": round(v.car_std, 5)}
            for k, v in by_filer.items()
        },
        "by_label_x_filer_type": {
            f"{k[0]}|{k[1]}": {"n": v.n, "car_mean": round(v.car_mean, 5), "car_std": round(v.car_std, 5)}
            for k, v in by_label_filer.items()
        },
        "cars": [
            {"filing_date": c.filing_date, "filer_cik": c.filer_cik,
             "filer_type": c.filer_type, "intent_label": c.intent_label,
             "horizon_days": c.horizon_days, "car_target": c.car_target,
             "method": c.method}
            for c in cars
        ],
        "skipped": skipped,
    }
    atomic_write_json(ROOT / "data" / "cars.json", summary)

    print("\n=== event study summary ===")
    head = {k: v for k, v in summary.items() if k not in ("cars", "skipped")}
    print(json.dumps(head, indent=2))
    return 0


def _top_skip_reasons(skipped: list[dict]) -> dict:
    from collections import Counter
    c = Counter()
    for s in skipped:
        # group by error type, drop ticker-specific detail
        reason = s["reason"].split(":")[0]
        c[reason] += 1
    return dict(c)


if __name__ == "__main__":
    sys.exit(main())
