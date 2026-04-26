"""LLM-judge oracle: Claude Opus 4.7 labels 200 filings (30 user-overlap + 170 fresh).

Why Opus 4.7 as judge: more capable than the 3-model ensemble (Haiku /
Llama-3.3-70B / GPT-4o-mini), so it serves as a strong external
reference for the kappa measurement. Deliberate overlap with the 30
user-labeled cases lets us compute kappa(human, opus) on the same items.

Why an in-script retry instead of the shared client's @retry: project X
([sec-comment-letter-alpha/src/.../llm.py]) discovered that
`OpenRouterClient.complete`'s tenacity decorator, combined with httpx +
filelock on Windows, raises `LocalProtocolError` deterministically on
retry attempts. Single-attempt retry with a manual outer backoff loop
sidesteps it. Same pattern adopted here.

Outputs:
  data/opus_judge_200.json — per-filing Opus label + cost ledger snapshot
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import tenacity

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json
from shared_utils.openrouter_client import OpenRouterClient

from activist_intent_llm.chains import collect_records, resolve_chains
from activist_intent_llm.classify import (
    LABEL_VALUES,
    PROMPT_TEMPLATE,
    _parse_json_response,
)
from activist_intent_llm.config import load_env


JUDGE_MODEL = "anthropic/claude-opus-4.7"
N_TARGET = 200
N_USER_OVERLAP = 30
EXCLUDE_FORMS = {"SC 13G", "SC 13G/A"}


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


def call_one(client: OpenRouterClient, *, model: str, prompt: str,
             max_tokens: int = 256, temperature: float = 0.0,
             attempts: int = 4, backoff_base_sec: float = 2.0) -> dict:
    """X-borrowed pattern: bypass the broken multi-attempt tenacity layer."""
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


def _select_sample(rng: random.Random) -> tuple[list, list[str]]:
    """Return (resolved_filings, accession_order) where the first 30 are
    the user-oracle accessions in original order, then 170 fresh stratified."""
    keys_p = ROOT / "data" / "oracle_30_keys.json"
    if not keys_p.exists():
        raise FileNotFoundError("data/oracle_30_keys.json missing — run build_oracle first")
    user_accs = list(json.loads(keys_p.read_text(encoding="utf-8")).keys())

    records = collect_records()
    resolved = resolve_chains(records)
    by_acc = {r.record.accession: r for r in resolved}

    overlap: list = []
    missing: list[str] = []
    for acc in user_accs[:N_USER_OVERLAP]:
        if acc in by_acc and by_acc[acc].item4_text:
            overlap.append(by_acc[acc])
        else:
            missing.append(acc)

    # Fresh 170: stratified by (filer, issuer) chain, excluding overlap accs
    overlap_set = {r.record.accession for r in overlap}
    by_chain: dict[tuple[str, str], list] = defaultdict(list)
    for rf in resolved:
        if rf.record.accession in overlap_set:
            continue
        if rf.record.form in EXCLUDE_FORMS:
            continue
        if not rf.item4_text:
            continue
        key = (rf.record.filer_cik, rf.record.metadata.issuer_name_norm or "?")
        by_chain[key].append(rf)
    chain_keys = list(by_chain.keys())
    rng.shuffle(chain_keys)
    fresh: list = []
    # First pass: at most one per chain (max diversity)
    for key in chain_keys:
        members = by_chain[key]
        members.sort(
            key=lambda r: (
                0 if r.record.form == "SC 13D" else 1,
                -(int(r.record.filing_date.replace("-", "")) if r.record.filing_date else 0),
            )
        )
        fresh.append(members[0])
        if len(fresh) >= (N_TARGET - len(overlap)):
            break
    # Second pass: top up by sampling additional members of chains if not enough
    if len(fresh) < (N_TARGET - len(overlap)):
        all_members: list = []
        seen = {r.record.accession for r in fresh}
        for members in by_chain.values():
            for m in members:
                if m.record.accession in seen:
                    continue
                all_members.append(m)
        rng.shuffle(all_members)
        fresh.extend(all_members[: (N_TARGET - len(overlap) - len(fresh))])

    sample = overlap + fresh
    return sample, missing


def main() -> int:
    load_env()
    out_path = ROOT / "data" / "opus_judge_200.json"

    rng = random.Random(20260425)
    sample, missing = _select_sample(rng)
    user_acc_set = set(json.loads(
        (ROOT / "data" / "oracle_30_keys.json").read_text(encoding="utf-8")
    ).keys())
    print(f"sample size: {len(sample)} (overlap missing: {len(missing)})", flush=True)

    client = OpenRouterClient(project="Y")
    usage_before = _read_usage()
    proj_before = float(usage_before.get("by_project", {}).get("Y", 0.0))
    n_entries_before = len(usage_before.get("entries", []))

    t0 = time.monotonic()
    out = []
    for i, rf in enumerate(sample, start=1):
        truncated = rf.item4_text[:8000]
        prompt = PROMPT_TEMPLATE.format(text=truncated)
        try:
            resp = call_one(client, model=JUDGE_MODEL, prompt=prompt,
                            max_tokens=256, temperature=0.0)
            content = resp["choices"][0]["message"]["content"]
            label, conf, rationale = _parse_json_response(content)
            err = None
        except Exception as e:
            label, conf, rationale = "unclear", 0.0, ""
            err = f"{type(e).__name__}: {e}"
        out.append({
            "accession": rf.record.accession,
            "form": rf.record.form,
            "filer_cik": rf.record.filer_cik,
            "filing_date": rf.record.filing_date,
            "issuer": rf.record.metadata.issuer_name_raw,
            "is_user_overlap": rf.record.accession in user_acc_set,
            "opus_label": label,
            "opus_confidence": conf,
            "opus_rationale": rationale,
            "error": err,
        })
        if i % 10 == 0 or i == len(sample):
            elapsed = time.monotonic() - t0
            print(f"  [{i}/{len(sample)}] {elapsed:.1f}s elapsed", flush=True)
            # incremental save in case of crash
            atomic_write_json(out_path, {
                "ts_utc": datetime.now(timezone.utc).isoformat(),
                "judge_model": JUDGE_MODEL,
                "n_done": i,
                "n_total": len(sample),
                "in_progress": i < len(sample),
                "results": out,
            })

    usage_after = _read_usage()
    proj_after = float(usage_after.get("by_project", {}).get("Y", 0.0))
    new_entries = usage_after.get("entries", [])[n_entries_before:]
    proj_delta = proj_after - proj_before

    summary = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "judge_model": JUDGE_MODEL,
        "n_total": len(sample),
        "n_overlap_with_user_oracle": len([r for r in out if r["is_user_overlap"]]),
        "errors": sum(1 for r in out if r["error"]),
        "cost": {
            "delta_project_Y_usd": round(proj_delta, 4),
            "per_filing_usd": round(proj_delta / len(sample), 6) if sample else 0.0,
            "n_api_calls": len(new_entries),
        },
        "label_dist": _label_dist(out),
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "in_progress": False,
        "results": out,
    }
    atomic_write_json(out_path, summary)
    print("\n=== opus judge summary ===")
    head = {k: v for k, v in summary.items() if k != "results"}
    print(json.dumps(head, indent=2))
    return 0


def _label_dist(rows: list[dict]) -> dict:
    from collections import Counter
    return dict(Counter(r["opus_label"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
