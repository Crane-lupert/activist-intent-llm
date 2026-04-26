"""Parse the user-filled oracle_30.md and compute Cohen's kappa vs ensemble.

Reads:
  data/oracle_30.md          — user typed `your_label: <value>` lines
  data/oracle_30_keys.json   — accession → ensemble prediction

Writes:
  data/oracle_kappa.json     — kappa, agreement matrix, mismatches

Day 3 advance gate: kappa > 0.7. Abandon trigger fires at kappa < 0.5.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.atomic_io import atomic_write_json


LABEL_VALUES = (
    "pure_investment", "strategic", "hostile", "passive_to_active", "unclear",
)

ACC_LINE = re.compile(r"\*\*Accession\*\*:\s*([0-9-]+)", re.IGNORECASE)
# Lenient: capture letters + spaces + dashes; normalize to canonical
# `pure_investment` form so labelers can write "pure investment" (space)
# or "pure-investment" (dash) without breaking the score.
LABEL_LINE = re.compile(
    r"`?your_label:\s*`?\s*([a-zA-Z][a-zA-Z _\-]*?)(?:\s*$|\s*`)",
    re.IGNORECASE | re.MULTILINE,
)
NOTES_LINE = re.compile(r"`?notes:\s*`?\s*(.*)", re.IGNORECASE)


def _normalize_label(raw: str) -> str:
    """lowercase, collapse spaces/dashes to underscores."""
    s = raw.strip().lower()
    s = re.sub(r"[\s\-]+", "_", s)
    return s


def _parse_form(form_text: str) -> dict[str, dict]:
    """Walk the markdown sequentially: each section starts with `## N/M ...`,
    contains an Accession line, then a `your_label:` line. Pair them in order."""
    sections = re.split(r"\n##\s+\d+/\d+\s+", form_text)
    parsed: dict[str, dict] = {}
    for sec in sections[1:]:
        m_acc = ACC_LINE.search(sec)
        m_lab = LABEL_LINE.search(sec)
        if not m_acc:
            continue
        acc = m_acc.group(1).strip()
        label_raw = _normalize_label(m_lab.group(1)) if m_lab else ""
        m_note = NOTES_LINE.search(sec)
        notes = m_note.group(1).strip() if m_note else ""
        # filter out the literal placeholder so empty rows show as blank
        if label_raw in {"", "value", "your_label"}:
            label_raw = ""
        parsed[acc] = {"user_label": label_raw, "notes": notes}
    return parsed


def cohens_kappa(rater_a: list[str], rater_b: list[str]) -> tuple[float, dict]:
    """Cohen's kappa for two raters with categorical labels.

    Returns (kappa, info) where info has:
      - n: number of paired items
      - po: observed agreement
      - pe: expected agreement by chance
      - confusion: dict[(a_label, b_label)] = count
    """
    assert len(rater_a) == len(rater_b)
    n = len(rater_a)
    if n == 0:
        return 0.0, {
            "n": 0, "po": 0.0, "pe": 0.0, "confusion": {},
            "user_label_dist": {}, "ensemble_label_dist": {},
        }
    confusion: dict[tuple[str, str], int] = {}
    for a, b in zip(rater_a, rater_b):
        confusion[(a, b)] = confusion.get((a, b), 0) + 1
    agree = sum(c for (a, b), c in confusion.items() if a == b)
    po = agree / n
    labels = sorted(set(rater_a) | set(rater_b))
    a_marg = {lab: sum(c for (x, _y), c in confusion.items() if x == lab) for lab in labels}
    b_marg = {lab: sum(c for (_x, y), c in confusion.items() if y == lab) for lab in labels}
    pe = sum(a_marg[lab] * b_marg[lab] for lab in labels) / (n * n)
    kappa = (po - pe) / (1 - pe) if (1 - pe) > 0 else 1.0 if po == 1.0 else 0.0
    return kappa, {
        "n": n,
        "po": round(po, 4),
        "pe": round(pe, 4),
        "confusion": {f"{a}|{b}": c for (a, b), c in confusion.items()},
        "user_label_dist": dict(Counter(rater_a)),
        "ensemble_label_dist": dict(Counter(rater_b)),
    }


def main() -> int:
    form_p = ROOT / "data" / "oracle_30.md"
    keys_p = ROOT / "data" / "oracle_30_keys.json"
    if not form_p.exists() or not keys_p.exists():
        print(f"missing inputs. expected:\n  {form_p}\n  {keys_p}")
        return 1

    parsed = _parse_form(form_p.read_text(encoding="utf-8"))
    keys = json.loads(keys_p.read_text(encoding="utf-8"))

    paired = []
    invalid = []
    blanks = []
    for acc, k in keys.items():
        ens = (k.get("ensemble_majority_label") or "unclear").lower()
        user = (parsed.get(acc, {}).get("user_label", "") or "").lower()
        notes = parsed.get(acc, {}).get("notes", "")
        row = {
            "accession": acc,
            "user_label": user,
            "ensemble_label": ens,
            "issuer": k.get("issuer"),
            "form": k.get("form"),
            "ensemble_disagreement": k.get("ensemble_disagreement", 0.0),
            "notes": notes,
        }
        if not user:
            blanks.append(row)
            continue
        if user not in LABEL_VALUES:
            invalid.append(row)
            continue
        paired.append(row)

    user_labels = [r["user_label"] for r in paired]
    ens_labels = [r["ensemble_label"] for r in paired]
    kappa, info = cohens_kappa(user_labels, ens_labels)

    mismatches = [r for r in paired if r["user_label"] != r["ensemble_label"]]

    out = {
        "kappa": round(kappa, 4),
        "info": info,
        "n_paired": len(paired),
        "n_blank": len(blanks),
        "n_invalid": len(invalid),
        "blanks": blanks,
        "invalid": invalid,
        "mismatches": mismatches,
        "gate_passed_0_7": kappa > 0.7,
        "abandon_trigger_below_0_5": kappa < 0.5,
    }
    atomic_write_json(ROOT / "data" / "oracle_kappa.json", out)

    print(f"kappa = {kappa:.4f}  (n={info['n']}, po={info['po']}, pe={info['pe']})")
    print(f"paired: {len(paired)} / blank: {len(blanks)} / invalid: {len(invalid)}")
    print(f"user dist: {info['user_label_dist']}")
    print(f"ensemble dist: {info['ensemble_label_dist']}")
    print(f"mismatches: {len(mismatches)}")
    if mismatches:
        for m in mismatches[:10]:
            print(f"  {m['accession']:25s} {m['form']:10s} user={m['user_label']:18s} ens={m['ensemble_label']:18s}  d={m['ensemble_disagreement']:.2f}")
    print(f"\nDay 3 gate (>0.7): {'PASS' if out['gate_passed_0_7'] else 'FAIL'}")
    if out["abandon_trigger_below_0_5"]:
        print("ABANDON TRIGGER (kappa < 0.5): schema 단순화 또는 중단 검토")
    return 0


if __name__ == "__main__":
    sys.exit(main())
