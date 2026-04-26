> **⚠️ KILLED 2026-04-26 — DO NOT RESUME WITHOUT NEW REFERENCE-VALIDATION**
>
> This project was formally killed due to data-layer contract failures
> (sample 257/20K target, κ 0.52/0.7 target, CAR coverage 65/257).
> The CLAUDE.md content below describes the original plan; it is preserved
> for reference but **not for execution**.
>
> Decision document: [kill_decision.md](kill_decision.md)
> Postmortem (meta-harness): `D:\vscode\meta-harness\audits\2026-04-26-activist-intent-llm-killed-postmortem.md`
> Resume conditions: `kill_decision.md` §5.

# Project Y — 13D/13G Activist Intent LLM Classification

## Purpose

SEC Schedule 13D/13G 공시의 **"Item 4. Purpose of Transaction"** 섹션을 multi-LLM 으로 intent 분류 후 event-driven alpha 측정. 2024-02 SEC 규제 강화 (13D 제출 5영업일 단축) 이후 새 regime 에서.

**핵심 가설**: "strategic/hostile" label + ensemble 낮은 disagreement 의 13D → 의도 명확 → post-filing 60일 target + peer alpha. "Pure investment" label 은 null.

**기여**: 
1. 2024 규제 변화 후 empirical regime 에서 13D signal 의 decay / shift 측정
2. LLM ensemble intent classification 의 cross-sectional alpha 는 prior art 없음 (Brav-Jiang-Partnoy-Thomas 2008 은 presence 만, intent 분류 아님)

---

## Dependencies

- SEC 데이터: `portfolio-coordination/sec-data/edgar-raw/schedule-13d-13g/` 에서 read
- OpenRouter: `OpenRouterClient(project="Y")`, project cap=6
- α pilot (if survive): Day 3 에 controversy subranking 결과 merge 여부 결정
- 체크포인트: 매일 08:00 / 20:00 KST

---

## 실행 계획 + Advance Gate

### Day 1 — Pipeline + queue
작업:
- 환경 셋업 (`uv venv`, `uv pip install -e .`, `uv pip install -e D:/vscode/portfolio-coordination/shared-utils`, `.env` 작성)
- SEC queue 에 13D + 13G 요청 (Russell 3000 + outside universe 13D 있는 경우)
- Period: 2014-2024 (pre/post 2024-02 regime 비교 가능)
- Parsing 코드 (`src/activist_intent_llm/parse.py`): SGML/HTML → Item 4 추출
- Sanity dry-run 10 건
- 저녁 체크포인트 작성

**Advance Gate (Day 1 EOD)**: 첫 500 건 fetch 완료, Item 4 추출 성공률 > 90%

### Day 2-3 — LLM intent classification
작업:
- 3 모델 ensemble (Gemma/Llama/Claude) 각각 intent label + confidence
- Label schema:
  - `pure_investment` — 단순 지분 보유
  - `strategic` — 영업/경영진 engagement 언급
  - `hostile` — 이사회 교체 / 공개 반대 / proxy fight
  - `passive_to_active` — 13G → 13D 전환
  - `unclear` — 텍스트 부족
- Confidence: 0-1
- Ensemble disagreement = 3 모델 label 간 variance

**Advance Gate (Day 3 EOD)**:
- 전 sample (~20K) classification 완료
- Oracle 30 건 수작업 label 과 κ > 0.7
- α pilot 생존 여부 확인 → survived 면 controversy score 를 13D Y 의 cross-feature 로 merge

### Day 4-5 — Event study + cross-sectional alpha
작업:
- CAR 계산: post-filing day 0 ~ day 60 (FF3 model adjusted)
- Target stock + peer stocks (same 4-digit SIC) 분리
- Factor 구성:
  - Label-weighted portfolio (hostile > strategic > passive)
  - Confidence-weighted (high confidence 만)
  - Disagreement-inverse-weighted (low disagreement 만)
- Pre/post 2024-02 regime 분할 + regime interaction test

**Advance Gate (Day 5 EOD)**:
- Event study statistically significant (p<0.05 for hostile label) — 또는 null 인정 시 "regime change reduced hostile signal" narrative
- Regime interaction test 완료

**미달 시**: signal 약함이면 methodology report + negative finding 으로 전환

### Day 6-7 — Rigor pass
작업:
- FDR 보정 (label × horizon = ~15 검정)
- Deflated Sharpe Ratio
- Bootstrap 신뢰구간 (filing-level cluster)
- Contamination audit: 유명 13D (Elliott, Starboard, Icahn) 에 대해 LLM 이 label 을 기업명 학습에서 유추하는지 (이름 mask 테스트)

**Advance Gate (Day 7 EOD)**: rigor pass 완료

### Day 8-10 — Dashboard
- Event study 시각화: label × horizon 매트릭스
- Pre/post 2024 regime split view
- 개별 filing drill-down (원문 + label + CAR)

### Day 11-13 — Writeup
- 논문 draft 10-12p: Brav-Jiang-Partnoy-Thomas 2008 extension 으로 positioning
- README + demo script

---

## Data Pipeline Spec

### 수집
- Filing types: `SC 13D`, `SC 13G`, `SC 13D/A`, `SC 13G/A` (amendments 포함)
- Universe: 모든 CIK (13D/G 는 filer 의 다양한 pool)
- Period: 2014-2024

### Parsing
- Item 4 섹션 regex + LLM fallback
- Subject company CIK 추출 → 주가 데이터 join

### Feature Schema
```json
{
  "filing_date": "YYYY-MM-DD",
  "filing_type": "SC 13D|SC 13G|...",
  "filer_name": "string",
  "subject_cik": "int",
  "intent_label": "pure_investment|strategic|hostile|passive_to_active|unclear",
  "confidence": 0.0-1.0,
  "ensemble_disagreement": 0.0-1.0,
  "post_2024_regime": bool
}
```

---

## 통계 Rigor Checklist

- [ ] IS/OOS: 2014-2021 IS, 2022-2024 OOS
- [ ] Regime split 2024-02 (post-deadline tightening)
- [ ] FDR 보정
- [ ] DSR
- [ ] Bootstrap CI
- [ ] Contamination audit (기업명/Filer 명 masking)
- [ ] Short-side feasibility check (SHO regulation, borrow cost)

---

## Abandon Criteria

1. Day 2 EOD n < 3000 (13D + 13G 합) → 기간 확장 또는 scope 축소
2. Oracle κ < 0.5 → schema 단순화
3. Main signal OOS CAR 신뢰구간 0 포함 + regime interaction 도 null → **methodology report ("Why 13D intent signal decayed post-2024 tightening")**
4. Budget: OpenRouter > $25 → 중단
5. Short-side 불가 (borrow cost > expected alpha) 확인 시 → long-only rebrand

---

## Deliverables + Interview Demo

후보 산출물 동일: repo / dashboard / paper / README / demo / CV 반영.

**Demo 5분 script**:
1. (30s) "I classified 20K Schedule 13D/13G Purpose-of-Transaction texts with multi-LLM ensemble. Hostile-label filings show CAR X bps over 60 days. Signal decayed N% post-2024-02 SEC tightening."
2. (90s) Dashboard: label heatmap + pre/post regime split
3. (90s) Rigor: FDR, DSR, contamination audit with Filer-name masking
4. (60s) Novel contribution: Brav-Jiang-Partnoy-Thomas 2008 는 presence-only, 본 프로젝트는 intent-specific + regime-aware
5. (30s) Public GitHub + SSRN draft.
