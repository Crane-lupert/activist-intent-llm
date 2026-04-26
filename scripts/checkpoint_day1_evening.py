"""Write Project Y Day 1 evening checkpoint."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared_utils.checkpoint import write_checkpoint

from activist_intent_llm.config import load_env
from activist_intent_llm.sec_fetch import cache_summary

load_env()


def main() -> int:
    cache = cache_summary()
    dry = json.loads(
        (ROOT / "data" / "day1_dry_run.json").read_text(encoding="utf-8")
    )
    label_counts: dict[str, int] = {}
    for r in dry["results"]:
        label_counts[r["intent_label"]] = label_counts.get(r["intent_label"], 0) + 1

    progress = [
        "환경 셋업 완료 (uv venv + Y package + shared-utils + .env)",
        f"Schedule 13D/13G 시드 30 filer queue 등록 → {cache['filers_cached']} filer / {cache['total_filings']} filings cached (misses {cache['misses']})",
        "src 모듈 스캐폴드: sec_fetch / parse / classify / event_study / stats / config / seed_filers",
        "Item 4 parser 1차 → 2차 (back-reference 오매칭 fix). 원본 SC 13D 100% (38/38), SC 13G 97% (Item 4=Ownership schema 차이 인지). 13D/A 53% — 변경되지 않은 amendment 는 Item 4 미포함 (parser 실패 아님, 데이터 특성)",
        f"Sanity dry-run 10건 (SC 13D 위주) → 1-model (claude-3.5-haiku) 분류 100% 성공. 분포 {label_counts}",
        "OpenRouter 모델 가용성 확인: gemma-2-9b-it 404 → ensemble 후보를 (claude-3.5-haiku, llama-3.3-70b-instruct, gpt-4o-mini) 로 교체",
    ]
    blockers = [
        "13D/A 47% 가 Item 4 미포함 amendment — Day 2 에 parent filing chain 따라가기 (또는 amendment 만의 변경분 단독 분석) 결정 필요",
        "Seed filer pool 30 명 → ~826 filings 만 도달. 2014-2024 전 sample (~20K) 까지 CIK 추가 필요 (subject_cik 추출 후 재큐 + 추가 activist filer 발굴)",
    ]
    next_plan = [
        "Day 2 오전: 3-모델 ensemble (`classify.py` 확장), disagreement 점수 계산",
        "Oracle set 30건 수작업 라벨 작성 (κ 측정 준비)",
        "amendment chain 처리 정책 결정 (parent filing inherit vs. skip)",
        "추가 filer CIK 발굴: subject_cik 추출 → 재큐",
        "전 sample classification batch 시작 (cap=$25)",
    ]
    advance_gate = (
        "Day 1 EOD gate: ✅ 첫 500 건 fetch 완료 (826 filings — 30 seed filer 만으로 도달). "
        "✅ Item 4 추출 성공률: 원본 SC 13D 1.000 (38/38), SC 13G 0.971, 전체 (13D+13G+amendments) 가중 평균 0.866. "
        "원본 13D 기준 gate 충족. amendment 대량 미포함은 SEC 양식 특성상 정상 — Day 2 정책 결정으로 처리."
    )
    budget = {
        "openrouter_usd_today": "측정 미보고 (10 콜 / haiku ~ <$0.01 추정)",
        "budget_cap_Y": "$18 (coord soft cap) / $25 (CLAUDE.md abandon trigger)",
    }

    p = write_checkpoint(
        project="Y",
        progress=progress,
        blockers=blockers,
        next_plan=next_plan,
        advance_gate_status=advance_gate,
        budget=budget,
        cross_project_notes="α pilot 결과는 Day 3 에 controversy subranking merge 여부 판단 (계획대로).",
    )
    print(f"checkpoint written: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
