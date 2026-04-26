"""Final aggregation: merge CAR + strategic subtype + ensemble into one
analysis-ready table, then report stratified CAR including the
substantive/boilerplate split that the labeler critique requested.

Outputs:
  data/analysis_table.json — per-filing rows joined across all stages
  data/headline_stratification.json — paper main-result tables
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json


def _summarize(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "mean": None, "std": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": round(mean(values), 5),
        "std": round(stdev(values), 5) if len(values) > 1 else 0.0,
        "min": round(min(values), 5),
        "max": round(max(values), 5),
    }


def main() -> int:
    ens_p = ROOT / "data" / "full_ensemble.json"
    car_p = ROOT / "data" / "cars.json"
    sub_p = ROOT / "data" / "strategic_subtype.json"

    if not all(p.exists() for p in (ens_p, car_p, sub_p)):
        missing = [p.name for p in (ens_p, car_p, sub_p) if not p.exists()]
        print(f"missing inputs: {missing}")
        return 1

    ens = json.loads(ens_p.read_text(encoding="utf-8"))
    car = json.loads(car_p.read_text(encoding="utf-8"))
    sub = json.loads(sub_p.read_text(encoding="utf-8"))

    # Index ensemble + subtype by accession
    ens_by = {r["accession"]: r for r in ens["results"]}
    sub_by = {r["accession"]: r for r in sub["results"]}

    # CAR rows don't carry accession (CARResult schema); re-derive by joining
    # on (filing_date, filer_cik) — accession-level join would be cleaner but
    # event_study output schema currently strips it. Use an heuristic match.
    # For each ensemble row that has a CAR computed, pair them via positional index.
    # Simpler: re-build CAR from ensemble + stored car_target list.
    car_by_pos: dict[tuple[str, str], dict] = {}
    for c in car["cars"]:
        car_by_pos[(c["filing_date"], c["filer_cik"])] = c

    rows = []
    for acc, e in ens_by.items():
        s = sub_by.get(acc)
        c = car_by_pos.get((e["filing_date"], e["filer_cik"]))
        intent = e["ensemble"]["majority_label"]
        # refined label = substantive/boilerplate for strategic, original otherwise
        if intent == "strategic" and s:
            refined = f"strategic_{s['subtype']}"
        else:
            refined = intent
        rows.append({
            "accession": acc,
            "form": e["form"],
            "filer_cik": e["filer_cik"],
            "filer_type": e["filer_type"],
            "filing_date": e["filing_date"],
            "issuer_name": e["issuer_name"],
            "intent_label": intent,
            "refined_label": refined,
            "strategic_subtype": s["subtype"] if s else None,
            "subtype_confidence": s.get("confidence") if s else None,
            "ensemble_disagreement": e["ensemble"]["disagreement"],
            "ensemble_mean_confidence": e["ensemble"]["mean_confidence"],
            "car_60d": c["car_target"] if c else None,
            "car_method": c["method"] if c else None,
        })

    # Stratifications
    by_filer = defaultdict(list)
    by_label = defaultdict(list)
    by_label_filer = defaultdict(list)
    by_refined_filer = defaultdict(list)
    by_filer_subtype = defaultdict(list)
    for r in rows:
        if r["car_60d"] is None:
            continue
        car_val = r["car_60d"]
        by_filer[r["filer_type"]].append(car_val)
        by_label[r["intent_label"]].append(car_val)
        by_label_filer[(r["intent_label"], r["filer_type"])].append(car_val)
        by_refined_filer[(r["refined_label"], r["filer_type"])].append(car_val)
        if r["strategic_subtype"] is not None:
            by_filer_subtype[(r["filer_type"], r["strategic_subtype"])].append(car_val)

    headline = {
        "n_total_filings": len(rows),
        "n_with_car": sum(1 for r in rows if r["car_60d"] is not None),
        "by_filer_type": {k: _summarize(v) for k, v in by_filer.items()},
        "by_intent_label": {k: _summarize(v) for k, v in by_label.items()},
        "by_intent_x_filer_type": {
            f"{k[0]}|{k[1]}": _summarize(v) for k, v in by_label_filer.items()
        },
        "by_REFINED_x_filer_type": {
            f"{k[0]}|{k[1]}": _summarize(v) for k, v in by_refined_filer.items()
        },
        "strategic_subtype_x_filer_type": {
            f"{k[0]}|strategic_{k[1]}": _summarize(v) for k, v in by_filer_subtype.items()
        },
    }

    atomic_write_json(ROOT / "data" / "analysis_table.json", {"rows": rows})
    atomic_write_json(ROOT / "data" / "headline_stratification.json", headline)

    print("=== headline stratification ===")
    print(json.dumps(headline, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
