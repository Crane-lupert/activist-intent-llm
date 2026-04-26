"""Sub-classify 'strategic'-labeled filings into substantive vs boilerplate.

Motivation (from labeler critique 2026-04-26): activist 13D CARs are
right-tail concentrated. The 'strategic' bucket lumps:
  - Substantive: specific demands (named candidates, capital allocation
    critiques, deadlines, public letters)
  - Boilerplate: legal hedging ("may engage in dialogue with management")

Splitting them lets the rigor pass test whether substantive-strategic
generates alpha that boilerplate-strategic does not.

Approach: Claude Opus 4.7 as judge with explicit rubric. Saves binary
sub-label + rationale per filing. Use after `full_ensemble.py` finishes.

Output: data/strategic_subtype.json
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

from activist_intent_llm.chains import collect_records, resolve_chains
from activist_intent_llm.classify import _parse_json_response
from activist_intent_llm.config import load_env


JUDGE_MODEL = "anthropic/claude-opus-4.7"

PROMPT_TEMPLATE = """You sub-classify SEC Schedule 13D Item 4 text that has already been labeled "strategic" (the filer expresses intent to engage with the issuer's management/board).

Decide whether the strategic intent is:
- "substantive": the filer cites SPECIFIC actions — named director candidates, formal nomination notices, public letters with concrete demands, capital-allocation critiques with detail, governance failures cited with examples, lawsuits or formal demands. The filer has clearly committed resources or made the campaign costly to abandon.
- "boilerplate": the filer uses GENERIC engagement language ("may engage in discussions", "review investment from time to time", "discuss strategic alternatives") without specific actions, named candidates, or concrete demands. Default legal-hedging language a passive filer also could use.

Return STRICT JSON: {{"subtype": "substantive" | "boilerplate", "confidence": 0..1, "rationale": "<<=200 chars, cite specific words>"}}

Item 4 text:
---
{text}
---

JSON only. No prose."""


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


def _call_one(client, *, model, prompt, max_tokens=256, temperature=0.0,
              attempts=4, backoff_base_sec=2.0):
    single = client.complete.retry_with(
        stop=tenacity.stop_after_attempt(1), reraise=True
    )
    last = None
    for i in range(attempts):
        try:
            return single(client, model=model, prompt=prompt,
                          max_tokens=max_tokens, temperature=temperature)
        except Exception as e:
            last = e
            if i + 1 < attempts:
                time.sleep(backoff_base_sec * (i + 1))
    raise last


def _parse_subtype(content: str) -> tuple[str, float, str]:
    """Lenient JSON parse for subtype response."""
    label, conf, rationale = _parse_json_response(content)
    # repurpose the existing parser, then map "label" → "subtype"
    import re
    s = content.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE | re.DOTALL)
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if not m:
        return "boilerplate", 0.0, "parse_error"
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return "boilerplate", 0.0, "parse_error"
    subtype = str(obj.get("subtype", "boilerplate")).lower().strip()
    if subtype not in ("substantive", "boilerplate"):
        subtype = "boilerplate"
    try:
        conf = float(obj.get("confidence", 0.0))
    except (TypeError, ValueError):
        conf = 0.0
    rationale = str(obj.get("rationale", ""))[:200]
    return subtype, max(0.0, min(1.0, conf)), rationale


def main() -> int:
    load_env()
    out_path = ROOT / "data" / "strategic_subtype.json"
    ensemble_path = ROOT / "data" / "full_ensemble.json"

    if not ensemble_path.exists():
        print("data/full_ensemble.json missing — run full_ensemble.py first")
        return 1
    full = json.loads(ensemble_path.read_text(encoding="utf-8"))
    if full.get("in_progress"):
        print(f"full_ensemble still in progress: {full.get('n_done')}/{full.get('n_total')}")
        return 1

    # Re-resolve chains so we can pull Item 4 text by accession (not stored in full_ensemble)
    records = collect_records()
    resolved = resolve_chains(records)
    text_by_acc = {r.record.accession: r.item4_text for r in resolved}

    strategic_rows = [r for r in full["results"]
                      if r["ensemble"]["majority_label"] == "strategic"]
    print(f"strategic-labeled filings: {len(strategic_rows)}", flush=True)
    if not strategic_rows:
        atomic_write_json(out_path, {"error": "no_strategic_rows"})
        return 0

    client = OpenRouterClient(project="Y")
    usage_before = _read_usage()
    proj_before = float(usage_before.get("by_project", {}).get("Y", 0.0))

    t0 = time.monotonic()
    out = []
    for i, r in enumerate(strategic_rows, start=1):
        text = text_by_acc.get(r["accession"], "")
        if not text:
            out.append({**_minimal(r), "subtype": "boilerplate",
                        "confidence": 0.0, "rationale": "missing_text"})
            continue
        prompt = PROMPT_TEMPLATE.format(text=text[:8000])
        try:
            resp = _call_one(client, model=JUDGE_MODEL, prompt=prompt,
                             max_tokens=256, temperature=0.0)
            content = resp["choices"][0]["message"]["content"]
            subtype, conf, rationale = _parse_subtype(content)
            err = None
        except Exception as e:
            subtype, conf, rationale = "boilerplate", 0.0, ""
            err = f"{type(e).__name__}: {e}"
        out.append({**_minimal(r), "subtype": subtype,
                    "confidence": conf, "rationale": rationale, "error": err})
        if i % 10 == 0 or i == len(strategic_rows):
            elapsed = time.monotonic() - t0
            print(f"  [{i}/{len(strategic_rows)}] {elapsed:.1f}s elapsed", flush=True)
            atomic_write_json(out_path, {
                "judge_model": JUDGE_MODEL,
                "n_done": i, "n_total": len(strategic_rows),
                "in_progress": i < len(strategic_rows),
                "results": out,
            })

    usage_after = _read_usage()
    proj_after = float(usage_after.get("by_project", {}).get("Y", 0.0))
    proj_delta = proj_after - proj_before

    dist = Counter(r["subtype"] for r in out)
    by_filer = {}
    for r in out:
        ft = r["filer_type"]
        by_filer.setdefault(ft, Counter())[r["subtype"]] += 1
    by_filer = {ft: dict(c) for ft, c in by_filer.items()}

    summary = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "judge_model": JUDGE_MODEL,
        "n_total": len(out),
        "n_errors": sum(1 for r in out if r.get("error")),
        "subtype_dist": dict(dist),
        "subtype_dist_by_filer_type": by_filer,
        "cost": {
            "delta_project_Y_usd": round(proj_delta, 4),
            "per_filing_usd": round(proj_delta / len(out), 6) if out else 0.0,
        },
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "in_progress": False,
        "results": out,
    }
    atomic_write_json(out_path, summary)
    head = {k: v for k, v in summary.items() if k != "results"}
    print("\n=== strategic subtype summary ===")
    print(json.dumps(head, indent=2))
    return 0


def _minimal(r: dict) -> dict:
    return {
        "accession": r.get("accession"),
        "form": r.get("form"),
        "filer_cik": r.get("filer_cik"),
        "filer_type": r.get("filer_type"),
        "filing_date": r.get("filing_date"),
        "issuer_name": r.get("issuer_name"),
    }


if __name__ == "__main__":
    sys.exit(main())
