# Project Y (activist-intent-llm) — KILL DECISION

**Killed**: 2026-04-26 KST
**Decided by**: 사용자, meta-harness 세션 후 결정
**Last commit**: `1308848` — `[Y][KILL] WIP snapshot at meta-harness kill decision`
**총 소요**: ~18 시간 (2026-04-25 11:56 → 2026-04-26 11:17)
**총 비용**: $3.25 / 1,472 OpenRouter calls (cap $25 의 13%)

---

## 1. Kill 사유

Three input-layer (data validity) contracts 동시 위반. 사전 등록한 5개 abandon
criteria 는 모두 *output-layer* trigger 라 mechanical 발화 안 됨. 그러나 그 위 layer
에서 데이터 자체의 유효성이 깨져 statistical evaluation 자체 의미 없음.

| Contract | 가정 | 실제 |
|---|---|---|
| Sample availability | 20,000 filings | 257 (1.3%) |
| Label rater methodology | Multi-rater κ ≥ 0.7 | Single non-expert labeler κ = 0.52 |
| Coverage | CAR 100% sample | CAR 65/257 = 25% |

상세 분석 + reference-class 학습:
[meta-harness postmortem](../../../meta-harness/audits/2026-04-26-activist-intent-llm-killed-postmortem.md).

---

## 2. Mechanical abandon criteria check (사전 등록 5개)

| # | Trigger | Threshold | 실제 | 발화? |
|---|---|---|---|---|
| 1 | Day 2 EOD n < 3000 | n ≥ 3000 | 257 | (시점 모호) |
| 2 | Oracle κ < 0.5 | κ ≥ 0.5 | 0.52 | **No** |
| 3 | Main signal CI ∋ 0 + regime null | — | 평가 불가 | **N/A** |
| 4 | OpenRouter > $25 | < $25 | $3.25 | **No** |
| 5 | Short-side infeasible | — | 평가 미진행 | **N/A** |

5 trigger 중 mechanical 발화 0. 그러나 input validity 무너져 결과 평가 자체 무의미.
이 사각지대가 meta-harness 의 abandon-criteria framework 에 data-validity trigger
category 추가 (4번째) 의 근거가 됨.

---

## 3. Status

- **Repo**: frozen (read-only intent). 자료 보존 목적, 추가 commit 없음.
- **SEC daemon**: queue 완전 drained (manifest 2026-04-26T02:15Z). Y prefix request 잔여 0건.
- **OpenRouter**: 사용 종료. 향후 refresh 시 portfolio-coordination 에서 cap 갱신.
- **Working tree**: clean. SHA `1308848` 가 kill 시점 snapshot.

---

## 4. 보존된 산출물 (재사용 가능)

이 repo 의 다음 자산은 향후 repo 가 lift-and-shift 가능:

### 4.1 Data
- `data/oracle_30.md` — 30 human-labeled filings (5-class)
- `data/oracle_30_korean.md` — Korean 번역 + SEC 법률 용어 glossary
- `data/LABELER_GUIDE.md` — 5-class schema spec (재사용 template)
- `data/full_ensemble.json` — 257 × 3 model ensemble outputs
- `data/strategic_subtype.json` — Opus substantive/boilerplate 분류
- `data/cars.json` — 65 events × 60d FF3-adjusted CAR
- `data/triangulation.json` — human/Opus/ensemble κ trio
- `data/headline_stratification.json` — stratified CAR (filer_type × intent)

### 4.2 Code modules
- `src/activist_intent_llm/parse.py` — SEC Item 4 extraction
- `src/activist_intent_llm/metadata.py`, `chains.py` — FilingMetadata + amendment chain
- `src/activist_intent_llm/classify_ensemble.py` — 3-model ensemble client
- `src/activist_intent_llm/sec_fetch.py` — daemon-mediated SEC fetch
- `src/activist_intent_llm/seed_filers.py` — `activist`/`passive` CIK tagging

### 4.3 Negative results (literature value)
- 단일-labeler 5-class κ ≈ 0.5 — 도메인 비전문가 single-rater 한계 실증
- Hostile CAR -2.22% on n=6 — Brav-2008 부호 반대 (단 noise 가능성 미배제)
- Strategic class 65.4% / Hostile 4.3% — LLM ensemble class imbalance 패턴
- Probe v2 (88% unanimous) vs full sample (73.5%) — selection bias 정량화

---

## 5. 재개 / 흡수 / 금지 조건

### 5.1 재개 (Y 자체 부활) 금지

이 repo 는 frozen. 같은 가설을 같은 universe / schema 로 다시 시도 금지 — 동일
contract failure 반복 위험.

### 5.2 흡수 (다른 repo 가 자산 사용) 허용

다음 자산은 새 repo 가 자유롭게 lift-and-shift:
- §4.1 의 모든 data artifacts
- §4.2 의 모든 code modules
- LABELER_GUIDE.md 의 5-class schema spec

단 새 repo 는 시작 전 다음 4-point checklist 통과 필수:

1. `audits/0000-<repo>-reference-validation.md` 의 §4.5 (data validity contracts)
   채워짐 — sample availability + rater methodology + coverage 셋 모두
2. abandon-criteria 의 trigger 가 4 categories (mechanism / product-market /
   resource / **data-validity**) 모두 ≥ 1 선언
3. Multi-rater 사전 확보 (단일 rater 만 가능 시 binary schema 로 단순화)
4. SEC daemon 의 priority + capacity probe (portfolio-coordination 의 open
   ticket — 의존 repo 인 경우)

### 5.3 후보 흡수 경로

- **13d-narrative-agent** (proposed, 별도 repo) — Y 의 parse.py / classify_ensemble /
  LABELER_GUIDE 재사용. 2-3주 prototype scope. 라벨러 피드백 §4.1.
- **Multi-rater 재라벨링** — oracle_30.md 보존 상태에서 추가 라벨러 1-2명 합류 시
  Fleiss κ 측정 가능. 재개는 Y 가 아닌 새 repo 에서.
- **OpenFIGI 보강 + 표본 확장** — CUSIP→ticker mapping 80%+ 확장 (1-2시간) +
  EDGAR full-text search 로 1500-3000건 도달 (1-2일). 단 새 repo 시작 (Y 부활 X).

---

## 6. 외부 reference

- meta-harness postmortem: [d:/vscode/meta-harness/audits/2026-04-26-activist-intent-llm-killed-postmortem.md]
- 라벨러 피드백 + 5 cross-cutting principles: [d:/vscode/meta-harness/audits/2026-04-26-13d-labeler-feedback-and-future-directions.md]
- 원 CLAUDE.md draft: [d:/vscode/meta-harness/audits/2026-04-25-project-Y-CLAUDE.md.draft.md]
- abandon-criteria framework: [d:/vscode/meta-harness/skills/abandon-criteria/SKILL.md]
- reference-validation-checklist: [d:/vscode/meta-harness/templates/reference-validation-checklist.md]

---

**END OF KILL DECISION**

이 파일이 Y 레포 root 에 commit 된 시점부터 Y 는 frozen.
