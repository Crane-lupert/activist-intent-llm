"""Project Y Day 2 evening checkpoint."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.checkpoint import write_checkpoint

from activist_intent_llm.config import load_env

load_env()


def _read_usage() -> float:
    coord = Path(os.environ["PORTFOLIO_COORD_ROOT"])
    p = coord / "openrouter-usage.json"
    if not p.exists():
        return 0.0
    raw = p.read_text(encoding="utf-8")
    try:
        u = json.loads(raw)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        u, _ = decoder.raw_decode(raw)
    return float(u.get("by_project", {}).get("Y", 0.0))


def main() -> int:
    kappa = json.loads((ROOT / "data" / "oracle_kappa.json").read_text(encoding="utf-8"))
    tri = json.loads((ROOT / "data" / "triangulation.json").read_text(encoding="utf-8"))
    full = json.loads((ROOT / "data" / "full_ensemble.json").read_text(encoding="utf-8"))
    car = json.loads((ROOT / "data" / "cars.json").read_text(encoding="utf-8"))
    sub = json.loads((ROOT / "data" / "strategic_subtype.json").read_text(encoding="utf-8"))
    headline = json.loads((ROOT / "data" / "headline_stratification.json").read_text(encoding="utf-8"))

    y_total = _read_usage()
    progress = [
        f"Day 2-3 LLM ensemble (haiku + llama-3.3-70b + gpt-4o-mini) full-cache 완료: {full['n_total']} 개 SC 13D + SC 13D/A (financial-firm filer only) 분류. cost ${full['cost']['delta_project_Y_usd']}.",
        f"Distribution: {full['label_dist']}",
        f"Oracle 30 라벨링 + κ 측정: human↔ensemble κ={kappa['kappa']}, opus↔ensemble κ={tri['summary'][1]['kappa']}, human↔opus κ={tri['summary'][2]['kappa']}",
        f"Strategic substratification (Opus 4.7 judge): substantive {sub['subtype_dist'].get('substantive',0)} / boilerplate {sub['subtype_dist'].get('boilerplate',0)}. cost ${sub['cost']['delta_project_Y_usd']}.",
        f"FF3-adjusted CAR(60d) computed for {car['n_computed']}/{car['n_input']} filings (190 missing ticker mapping). Headline result preview: strategic_substantive|activist mean={headline['by_REFINED_x_filer_type'].get('strategic_substantive|activist',{}).get('mean')}, hostile|activist mean={headline['by_REFINED_x_filer_type'].get('hostile|activist',{}).get('mean')}",
        "Filer-type stratification (Y-3 in action register) end-to-end wired: FilingMetadata → CARResult → analysis tables 모두 filer_type 캐리.",
        "Y-1/Y-2/Y-3 모듈 + 10 unit tests PASS (test_filer_pipeline.py).",
    ]
    blockers = [
        f"Day 3 EOD κ gate (>0.7) FAIL: human↔ensemble κ={kappa['kappa']}. Above abandon trigger 0.5 — methodology disclose 로 진행. 본인 라벨이 unclear 보수적 사용 + #21/23/28 의 strict-LABELER_GUIDE 미적용 (의도적 결정으로 받아들임) 이 주된 mismatch 원인.",
        f"전 sample target 20K → 실제 cache 257건 (financial firm 13D only). seed pool 50명 추가 큐 등록한 게 daemon FIFO 큐에 800+ 다른 프로젝트 요청 뒤로 막힘. Day 3 EOD 의 '전 sample classification 완료' gate 는 partial — 'sample 확장 정책' 별도 결정 필요.",
        f"CAR ticker mapping 65/257 = 25% coverage. Day 4 에 ISSUER_TICKER_OVERRIDES 확장 또는 SEC company_tickers.json 자동화 필요.",
    ]
    next_plan = [
        "Day 4: ticker mapping 확장 (190 missing 의 issuer name list 보고 자동 생성 후 manual override) → CAR coverage 80%+ 목표",
        "Day 4: peer basket (same-4-digit-SIC) 구현 — 현재 CARResult.car_peer_basket NaN",
        "Day 4: regime split (pre/post 2024-02 SEC tightening) interaction term 추가",
        "Day 5-7: rigor pass — FDR (label × horizon ~15 검정), Deflated Sharpe, bootstrap CI (filing-level cluster), contamination audit (filer-name masking)",
        "Day 8-10: Streamlit dashboard — label heatmap × regime split × per-filing drilldown",
    ]
    advance_gate = (
        f"Day 3 EOD: ❌ κ gate (>0.7) miss with human↔ensemble κ={kappa['kappa']}, but PASS abandon trigger 0.5. "
        f"전 sample classification은 financial-firm scope 257건 한정으로 완료 (target 20K 미달, 큐 병목). "
        f"Day 4 추가 ticker mapping 으로 CAR coverage 확장 + sample 확장 정책 결정 후 진행."
    )
    budget = {
        "Y_total_usd": round(y_total, 4),
        "Y_today_usage_breakdown": f"ensemble probes ~$0.13, opus_judge $1.43, full_ensemble $0.25, strategic_subtype $1.44",
        "remaining_to_$25_cap": round(25 - y_total, 4),
    }

    p = write_checkpoint(
        project="Y",
        progress=progress,
        blockers=blockers,
        next_plan=next_plan,
        advance_gate_status=advance_gate,
        budget=budget,
        cross_project_notes="Filer-type stratification lesson + LLM judge + κ triangulation 패턴은 X 프로젝트의 resolution_signal κ FAIL 에도 적용 가능 (notes/2026-04-26-13d-labeler-feedback... 참조).",
    )
    print(f"checkpoint written: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
