"""Full-cache ensemble run on every SC 13D + SC 13D/A from financial-firm filers.

Day 3 EOD gate: "전 sample classification 완료". With current cache (~250
13D+13D/A from financial firms), this is the de-facto full sample. Drives:
  - Day 4-5 event study labels (per-filing intent_label)
  - Day 6-7 rigor pass (cross-sectional CAR by intent stratum)

Uses the same X-borrowed single-attempt retry pattern as opus_judge to dodge
the Windows httpx LocalProtocolError hang on the shared client's tenacity
decorator.

Output: data/full_ensemble.json (incremental, crash-safe via per-batch save).
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import tenacity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json
from shared_utils.openrouter_client import OpenRouterClient

from activist_intent_llm.analysis_filter import filter_to_financial_firms
from activist_intent_llm.chains import collect_records, resolve_chains
from activist_intent_llm.classify import (
    DEFAULT_MODELS,
    LABEL_VALUES,
    PROMPT_TEMPLATE,
    _confidence_weighted_label,
    _parse_json_response,
    _shannon_disagreement,
)
from activist_intent_llm.config import load_env


EXCLUDE_FORMS = {"SC 13G", "SC 13G/A"}  # 13G's Item 4 = Ownership, not Purpose


def _read_usage() -> dict:
    coord = Path(os.environ["PORTFOLIO_COORD_ROOT"])
    p = coord / "openrouter-usage.json"
    if not p.exists():
        return {"total_usd": 0.0, "by_project": {}, "entries": []}
    raw = p.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        obj, _ = decoder.raw_decode(raw)
        return obj


def _call_one(client: OpenRouterClient, *, model: str, prompt: str,
              max_tokens: int = 256, temperature: float = 0.0,
              attempts: int = 4, backoff_base_sec: float = 2.0) -> dict:
    """Single-attempt + outer manual retry. See opus_judge.py for rationale."""
    single = client.complete.retry_with(
        stop=tenacity.stop_after_attempt(1), reraise=True
    )
    last: BaseException | None = None
    for i in range(attempts):
        try:
            return single(client, model=model, prompt=prompt,
                          max_tokens=max_tokens, temperature=temperature)
        except Exception as e:
            last = e
            if i + 1 < attempts:
                time.sleep(backoff_base_sec * (i + 1))
    assert last is not None
    raise last


def _classify_one(text: str, model: str, client: OpenRouterClient) -> dict:
    prompt = PROMPT_TEMPLATE.format(text=text[:8000])
    resp = _call_one(client, model=model, prompt=prompt, max_tokens=256, temperature=0.0)
    content = resp["choices"][0]["message"]["content"]
    label, conf, rationale = _parse_json_response(content)
    return {"model": model, "label": label, "confidence": conf, "rationale": rationale}


def _ensemble(text: str, models: tuple[str, ...], client: OpenRouterClient) -> dict:
    per_model = []
    errors = []
    for m in models:
        try:
            per_model.append(_classify_one(text, m, client))
        except Exception as e:
            errors.append(f"{m}:{type(e).__name__}")
    if not per_model:
        return {
            "majority_label": "unclear", "majority_count": 0,
            "disagreement": 0.0, "mean_confidence": 0.0,
            "weighted_label": "unclear",
            "per_model": [], "n_errors": len(errors), "error_models": errors,
        }
    labels = [c["label"] for c in per_model]
    counts = Counter(labels)
    majority_label, majority_count = counts.most_common(1)[0]
    disagreement = _shannon_disagreement(labels)
    mean_conf = sum(c["confidence"] for c in per_model) / len(per_model)
    # build a fake Classification-shaped dict for weighted-label helper
    from types import SimpleNamespace
    cls_objs = [SimpleNamespace(**c) for c in per_model]
    weighted = _confidence_weighted_label(cls_objs)
    return {
        "majority_label": majority_label, "majority_count": majority_count,
        "disagreement": disagreement, "mean_confidence": mean_conf,
        "weighted_label": weighted,
        "per_model": per_model,
        "n_errors": len(errors), "error_models": errors,
    }


def _save_progress(out_path: Path, header: dict, results: list, in_progress: bool) -> None:
    atomic_write_json(out_path, {**header, "in_progress": in_progress, "results": results})


def main() -> int:
    load_env()
    out_path = ROOT / "data" / "full_ensemble.json"

    records = collect_records()
    resolved = resolve_chains(records)
    # Y-3: financial-firm filter is the default analysis universe
    kept, audit = filter_to_financial_firms(resolved)
    # Drop 13G — different schema
    sample = [r for r in kept if r.record.form not in EXCLUDE_FORMS and r.item4_text]

    print(f"input resolved: {len(resolved)}", flush=True)
    print(f"financial-firm filter audit: {audit.n_input}/{audit.n_kept}/{audit.n_dropped} (in/kept/dropped)", flush=True)
    print(f"final sample (13D+13D/A only, financial firm only): {len(sample)}", flush=True)

    if not sample:
        atomic_write_json(out_path, {"error": "empty_sample"})
        return 1

    client = OpenRouterClient(project="Y")
    usage_before = _read_usage()
    proj_before = float(usage_before.get("by_project", {}).get("Y", 0.0))
    n_entries_before = len(usage_before.get("entries", []))

    header = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "models": list(DEFAULT_MODELS),
        "n_total": len(sample),
        "filer_filter": "financial_firms_only",
        "form_filter": "exclude_13G",
    }

    t0 = time.monotonic()
    results = []
    for i, rf in enumerate(sample, start=1):
        ens = _ensemble(rf.item4_text, DEFAULT_MODELS, client)
        results.append({
            "accession": rf.record.accession,
            "form": rf.record.form,
            "filer_cik": rf.record.filer_cik,
            "filer_type": rf.record.filer_type,
            "filing_date": rf.record.filing_date,
            "issuer_name": rf.record.metadata.issuer_name_raw,
            "cusip": rf.record.metadata.cusip,
            "item4_inherited": rf.item4_inherited,
            "item4_chars": len(rf.item4_text),
            "ensemble": ens,
        })
        if i % 10 == 0 or i == len(sample):
            elapsed = time.monotonic() - t0
            rate = i / elapsed if elapsed > 0 else 0
            eta = (len(sample) - i) / rate if rate > 0 else 0
            print(f"  [{i}/{len(sample)}] {elapsed:.1f}s elapsed | rate {rate:.2f}/s | ETA {eta/60:.1f}min", flush=True)
            _save_progress(out_path, header, results, in_progress=(i < len(sample)))

    usage_after = _read_usage()
    proj_after = float(usage_after.get("by_project", {}).get("Y", 0.0))
    new_entries = usage_after.get("entries", [])[n_entries_before:]
    proj_delta = proj_after - proj_before

    label_dist = Counter(r["ensemble"]["majority_label"] for r in results)
    by_filer_type = {}
    for r in results:
        ft = r["filer_type"]
        by_filer_type.setdefault(ft, Counter())[r["ensemble"]["majority_label"]] += 1
    by_filer_type = {ft: dict(c) for ft, c in by_filer_type.items()}

    summary = {
        **header,
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "in_progress": False,
        "cost": {
            "delta_project_Y_usd": round(proj_delta, 4),
            "per_filing_usd": round(proj_delta / len(sample), 6) if sample else 0.0,
            "n_api_calls": len(new_entries),
        },
        "label_dist": dict(label_dist),
        "label_dist_by_filer_type": by_filer_type,
        "results": results,
    }
    atomic_write_json(out_path, summary)
    head = {k: v for k, v in summary.items() if k != "results"}
    print("\n=== full ensemble summary ===")
    print(json.dumps(head, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
