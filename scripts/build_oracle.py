"""Generate the oracle 30-label form for the user.

Strata (target 30):
  - 12 from majority='strategic'      (most populated label in probe data)
  - 8  from majority='pure_investment'
  - 5  from majority='hostile' / 'passive_to_active' / 'unclear'  (minority but
        critical — without these the kappa is computed on a degenerate label space)
  - 5  from non-unanimous (disagreement >= 0.5) boundary cases — these test
        whether human + ensemble agree where models internally disagree

Sources: probe v1 (50) + probe v2 (51), deduped by accession.

Outputs:
  data/oracle_30.md    — human reads + types `your_label: <value>` line
  data/oracle_30_keys.json — accession → ensemble prediction (NOT shown to
                              user; used by score_oracle.py to compute kappa)
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json, atomic_write_text


PROBE_PATHS = [
    ROOT / "data" / "day2_probe.json",
    ROOT / "data" / "day2_probe_v2.json",
]

LABEL_VALUES = (
    "pure_investment", "strategic", "hostile", "passive_to_active", "unclear",
)

TARGET_N = 30


def _load_results() -> list[dict]:
    """Union of probe results, deduped by accession."""
    seen: dict[str, dict] = {}
    for p in PROBE_PATHS:
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        for r in data.get("results", []):
            acc = r.get("accession") or ""
            if not acc or acc in seen:
                continue
            seen[acc] = r
    return list(seen.values())


def _stratify(rows: list[dict], rng: random.Random) -> list[dict]:
    by_label: dict[str, list[dict]] = defaultdict(list)
    boundary: list[dict] = []
    for r in rows:
        e = r.get("ensemble") or r  # probe v1 used flat key
        ml = e.get("majority_label") or r.get("intent_label") or "unclear"
        d = e.get("disagreement", 0.0)
        if d >= 0.5:
            boundary.append(r)
        by_label[ml].append(r)

    picks: list[dict] = []
    plan = [
        ("strategic", 12),
        ("pure_investment", 8),
        ("hostile", 4),
        ("unclear", 1),
        ("passive_to_active", 0),  # none in current data
    ]
    for label, n in plan:
        pool = by_label.get(label, [])
        rng.shuffle(pool)
        picks.extend(pool[:n])

    # Add boundary cases not already picked
    have = {r.get("accession") for r in picks}
    rng.shuffle(boundary)
    for b in boundary:
        if len(picks) >= TARGET_N:
            break
        if b.get("accession") not in have:
            picks.append(b)
            have.add(b.get("accession"))

    # Top up to TARGET_N from any remaining
    if len(picks) < TARGET_N:
        leftover = [r for r in rows if r.get("accession") not in have]
        rng.shuffle(leftover)
        picks.extend(leftover[:TARGET_N - len(picks)])

    return picks[:TARGET_N]


def _enrich_with_text(picks: list[dict]) -> list[dict]:
    """probe results don't carry full Item 4 text — re-derive from cache."""
    from activist_intent_llm.chains import collect_records, resolve_chains
    by_acc = {p["accession"]: p for p in picks}
    enriched: list[dict] = []
    records = collect_records()
    resolved = resolve_chains(records)
    for rf in resolved:
        acc = rf.record.accession
        if acc not in by_acc:
            continue
        p = dict(by_acc[acc])
        p["_item4_text"] = rf.item4_text
        p["_issuer_name_raw"] = rf.record.metadata.issuer_name_raw
        p["_filing_date"] = rf.record.filing_date
        p["_form"] = rf.record.form
        p["_filer_cik"] = rf.record.filer_cik
        p["_inherited"] = rf.item4_inherited
        enriched.append(p)
    # preserve picks order
    order = {p["accession"]: i for i, p in enumerate(picks)}
    enriched.sort(key=lambda p: order.get(p["accession"], 999))
    return enriched


def _render_form(items: list[dict]) -> str:
    out = []
    out.append("# Oracle Labels — Project Y\n")
    out.append("**Task**: 각 filing 의 Item 4 텍스트를 읽고 5 라벨 중 하나를 `your_label:` 줄에 적어주세요.\n")
    out.append("**라벨**: `pure_investment` | `strategic` | `hostile` | `passive_to_active` | `unclear`\n")
    out.append("**중립 안내**: LLM 이 어떻게 판단했는지는 채점 직전까지 가려져 있습니다 (별도 keys 파일).\n")
    out.append("**기준**: CLAUDE.md schema —")
    out.append("- pure_investment: 단순 보유, 운영 개입 의사 없음")
    out.append("- strategic: 경영진/이사회 engagement 의사 (제안, 논의 등)")
    out.append("- hostile: 이사회 교체, proxy fight, 공개 반대")
    out.append("- passive_to_active: 13G→13D 전환 명시")
    out.append("- unclear: 판단 불가\n")
    out.append("---\n")

    for i, p in enumerate(items, start=1):
        out.append(f"## {i}/{len(items)} — `{p['_form']}`")
        out.append(f"- **Issuer**: {p.get('_issuer_name_raw') or 'unknown'}")
        out.append(f"- **Filer CIK**: {p.get('_filer_cik','?')}")
        out.append(f"- **Filing date**: {p.get('_filing_date','?')}")
        out.append(f"- **Accession**: {p['accession']}")
        if p.get("_inherited"):
            out.append("- *Note*: Amendment Item 4 inherited from prior chain filing.")
        out.append("")
        out.append("### Item 4 text")
        text = (p.get("_item4_text") or "").strip()
        if len(text) > 4000:
            text = text[:4000] + "\n\n... [truncated, full text in cache]"
        out.append("```")
        out.append(text)
        out.append("```")
        out.append("")
        out.append("### Your label")
        out.append("`your_label: `  ← 위 5 라벨 중 하나 적기")
        out.append("`notes: `  ← (선택) 판단 근거 짧게")
        out.append("\n---\n")

    return "\n".join(out)


def main() -> int:
    rng = random.Random(20260425)
    rows = _load_results()
    if not rows:
        print("no probe results — run ensemble probes first")
        return 1
    picks = _stratify(rows, rng)
    enriched = _enrich_with_text(picks)

    form = _render_form(enriched)
    atomic_write_text(ROOT / "data" / "oracle_30.md", form)

    keys = {
        p["accession"]: {
            "filer_cik": p.get("_filer_cik"),
            "form": p.get("_form"),
            "issuer": p.get("_issuer_name_raw"),
            "ensemble_majority_label": (p.get("ensemble") or p).get("majority_label")
                                       or p.get("intent_label"),
            "ensemble_disagreement": (p.get("ensemble") or {}).get("disagreement", 0.0),
            "ensemble_mean_confidence": (p.get("ensemble") or {}).get("mean_confidence")
                                       or p.get("confidence", 0.0),
            "inherited": p.get("_inherited", False),
        }
        for p in enriched
    }
    atomic_write_json(ROOT / "data" / "oracle_30_keys.json", keys)

    print(f"wrote oracle form: {len(enriched)} items → data/oracle_30.md")
    print(f"wrote keys (hidden): data/oracle_30_keys.json")
    print("\nstratification:")
    from collections import Counter
    label_counts = Counter(
        (p.get("ensemble") or p).get("majority_label") or p.get("intent_label")
        for p in enriched
    )
    print(f"  by ensemble majority: {dict(label_counts)}")
    boundary = sum(1 for p in enriched if (p.get("ensemble") or {}).get("disagreement", 0.0) >= 0.5)
    print(f"  boundary cases (disagreement>=0.5): {boundary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
