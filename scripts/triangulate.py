"""Three-way kappa triangulation: human vs ensemble vs Opus judge.

Reads:
  data/oracle_30.md         — user-filled labels
  data/oracle_30_keys.json  — ensemble label per oracle accession
  data/opus_judge_200.json  — Opus label per 200 accessions (incl. 30 overlap)

Computes (always restricted to overlap-of-rows):
  kappa(human, ensemble)    — original Day 3 gate (n=30)
  kappa(opus,  ensemble)    — judge vs ensemble (n=200)
  kappa(human, opus)        — judge vs human on overlap (n=30)

Interpretation guide:
  - All 3 high (≥0.7): ensemble is reliable. Day 3 gate PASS.
  - kappa(human,opus) high but kappa(human,ensemble) low: ensemble lags
    behind a stronger judge. Schema is OK, ensemble model mix needs upgrading.
  - kappa(human,opus) low but kappa(opus,ensemble) high: humans + LLMs disagree
    systemically — schema is the problem (or human is mis-labelling).
  - kappa(opus,ensemble) ≈ kappa(human,ensemble): consistent — judge corroborates.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from shared_utils.atomic_io import atomic_write_json

from score_oracle import _parse_form, cohens_kappa, LABEL_VALUES


def main() -> int:
    form_p = ROOT / "data" / "oracle_30.md"
    keys_p = ROOT / "data" / "oracle_30_keys.json"
    opus_p = ROOT / "data" / "opus_judge_200.json"

    if not opus_p.exists():
        print("opus_judge_200.json missing — wait for opus_judge.py to finish")
        return 1
    keys = json.loads(keys_p.read_text(encoding="utf-8"))
    opus = json.loads(opus_p.read_text(encoding="utf-8"))
    if opus.get("in_progress"):
        print(f"opus judge still in progress: {opus.get('n_done')}/{opus.get('n_total')}")
        return 1
    parsed_form = _parse_form(form_p.read_text(encoding="utf-8")) if form_p.exists() else {}

    opus_by_acc = {r["accession"]: r for r in opus["results"]}

    # Build paired vectors
    human_v_ensemble: list[tuple[str, str, str]] = []  # (acc, human, ensemble)
    opus_v_ensemble: list[tuple[str, str, str]] = []
    human_v_opus: list[tuple[str, str, str]] = []

    for acc, k in keys.items():
        ens = (k.get("ensemble_majority_label") or "unclear").lower()
        human = (parsed_form.get(acc, {}).get("user_label", "") or "").lower()
        opus_label = (opus_by_acc.get(acc, {}).get("opus_label") or "").lower()
        human_valid = human in LABEL_VALUES
        opus_valid = opus_label in LABEL_VALUES
        if human_valid:
            human_v_ensemble.append((acc, human, ens))
        if opus_valid:
            opus_v_ensemble.append((acc, opus_label, ens))
        if human_valid and opus_valid:
            human_v_opus.append((acc, human, opus_label))

    # Add the additional 170 (Opus-only) rows to opus_v_ensemble — but their
    # ensemble label needs to come from somewhere. We don't have ensemble for
    # these (only for the 30 user-overlap, computed from probe data). So
    # opus_v_ensemble is restricted to the 30 overlap. To get a 200-row
    # comparison, we'd need to run the ensemble on all 200 — see Day 3 plan.
    # For now: report what we can.
    def _kappa_block(triples, name):
        a = [t[1] for t in triples]
        b = [t[2] for t in triples]
        kappa, info = cohens_kappa(a, b)
        return {"name": name, "n": len(triples), "kappa": round(kappa, 4),
                "po": info.get("po"), "pe": info.get("pe")}

    h_e = _kappa_block(human_v_ensemble, "human_vs_ensemble")
    o_e = _kappa_block(opus_v_ensemble, "opus_vs_ensemble")
    h_o = _kappa_block(human_v_opus, "human_vs_opus")

    # Mismatch tables
    def _mismatches(triples, ka, kb):
        return [
            {"accession": acc, ka: a, kb: b,
             "issuer": keys.get(acc, {}).get("issuer"),
             "form": keys.get(acc, {}).get("form")}
            for acc, a, b in triples if a != b
        ]
    out = {
        "summary": [h_e, o_e, h_o],
        "mismatches": {
            "human_vs_ensemble": _mismatches(human_v_ensemble, "human", "ensemble"),
            "opus_vs_ensemble": _mismatches(opus_v_ensemble, "opus", "ensemble"),
            "human_vs_opus": _mismatches(human_v_opus, "human", "opus"),
        },
        "gates": {
            "day3_kappa_human_vs_ensemble_gt_0_7": h_e["kappa"] > 0.7,
            "abandon_human_vs_ensemble_lt_0_5": h_e["kappa"] < 0.5,
            "kappa_opus_vs_ensemble_gt_0_7": o_e["kappa"] > 0.7,
            "kappa_human_vs_opus_gt_0_7": h_o["kappa"] > 0.7,
        },
        "diagnosis_hint": _diagnose(
            h_e["kappa"], o_e["kappa"], h_o["kappa"], h_n=h_e["n"]
        ),
    }
    atomic_write_json(ROOT / "data" / "triangulation.json", out)

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=== triangulation ===")
    for s in out["summary"]:
        print(f"  {s['name']:24s} n={s['n']:3d}  kappa={s['kappa']:+.4f}  (po={s['po']}, pe={s['pe']})")
    print(f"\ndiagnosis: {out['diagnosis_hint']}")
    return 0


def _diagnose(h_e: float, o_e: float, h_o: float, *,
              h_n: int = 0) -> str:
    # Special case: human labels not yet provided
    if h_n == 0:
        if o_e >= 0.7:
            return f"awaiting human labels. opus_vs_ensemble={o_e:.2f} (>=0.7 → ensemble corroborated by strong judge)"
        if o_e >= 0.5:
            return f"awaiting human labels. opus_vs_ensemble={o_e:.2f} (between 0.5 and 0.7 → ensemble partially aligned with strong judge; human labels needed for Day 3 gate)"
        return f"awaiting human labels. opus_vs_ensemble={o_e:.2f} (<0.5 → ensemble systematically diverges from Opus, schema redesign likely)"
    if h_e >= 0.7 and o_e >= 0.7 and h_o >= 0.7:
        return "all three agree (>=0.7) — ensemble reliable, gate PASS"
    if h_o >= 0.7 and h_e < 0.7:
        return "human and Opus agree, but ensemble lags — upgrade ensemble model mix"
    if o_e >= 0.7 and h_o < 0.7:
        return "ensemble and Opus agree, human disagrees — schema or labeler-training issue"
    if h_e < 0.5 and h_o < 0.5:
        return "human disagrees with both LLMs — likely labeler error or schema unclear to human"
    if all(k < 0.5 for k in (h_e, o_e, h_o)):
        return "all disagree — schema is fundamentally broken, redesign required"
    return "mixed signal — inspect mismatches by label-pair to identify which classes confuse which rater"


if __name__ == "__main__":
    sys.exit(main())
