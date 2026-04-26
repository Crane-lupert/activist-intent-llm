# 라벨러 가이드 — Schedule **13D** Intent 분류

> **중요**: 이 작업은 **Schedule 13D 만** 다룹니다 (SC 13D + SC 13D/A 수정본). 13G 는 포함되지 않으며, **13G 의 Item 4 는 의미가 다르므로 13G 를 참고하지 마세요**.

> 안녕하세요. 이 라벨링은 짧은 인터뷰용 포트폴리오 프로젝트의 핵심 검증 단계입니다. 30건만 읽고 라벨 적어주시면 됩니다. **30-60분** 정도 소요 예상.

---

## 1. 이 프로젝트가 뭔가요

미국 SEC 가 의무화한 **Schedule 13D / 13G** 공시 — 어떤 기관/개인이 상장사 지분 5% 이상을 소유했을 때 의무 제출하는 양식입니다.

- **Schedule 13D**: 능동적 보유자용. 운영 개입 / 이사회 변경 / proxy fight 등 의도가 있을 때. **Item 4 = "Purpose of Transaction"** ← 이번 작업이 라벨링하는 텍스트
- **Schedule 13G**: 수동적 보유자용 (Vanguard / BlackRock 같은 index fund). 단순 보유. **Item 4 = "Ownership"** (지분 % 만 나열, purpose 텍스트 없음) ← **이번 작업과 무관**

이 프로젝트는 13D 의 Item 4 자유서술 텍스트만 분석합니다. 13G 는 정의상 모두 `pure_investment` 이라 LLM 분류 자체가 불필요. **`oracle_30.md` 안에는 13G 가 한 건도 없습니다** — 만약 EDGAR 에서 13G 를 별도로 보셨다면 그건 이 작업과 관련 없으니 무시하셔도 됩니다.

이 프로젝트의 목표:
1. LLM 3개 (Claude / Llama / GPT) 를 ensemble 로 묶어 Item 4 텍스트의 **의도 (intent)** 를 5 라벨 중 하나로 자동 분류
2. 분류된 의도가 실제로 향후 60일 주가 수익률을 예측하는지 (event study) 검증
3. 2024년 2월 SEC 규제 강화 (제출기한 10→5영업일 단축) 전후로 신호 변화 측정

**이 라벨링이 차지하는 역할**: LLM 의 자동 분류가 정말 "사람이 보기에도 맞는 분류" 인지 확인하는 정합성 (validity) 검증. Cohen's κ (chance-corrected agreement) 라는 통계로 LLM ↔ 사람 일치도 측정합니다. **κ ≥ 0.7** 이 나와야 이후 모든 분석 결과가 신뢰 가능. 0.5 미만이면 프로젝트 schema 자체를 재설계해야 합니다.

병렬로 **Claude Opus** (가장 큰 모델) 도 200건 라벨링 중. 30건은 사람-Opus-ensemble 3-way 비교 (triangulation) 에 쓰임 — 사람이 도메인 전문가가 아닐 가능성을 cross-check 해줍니다.

---

## 2. 라벨 5종 — 정확한 정의 + 예시

각 라벨을 결정할 때 핵심 질문은 **"이 filer 는 단지 보유만 할 의도인가, 아니면 회사 운영에 개입할 의도인가, 아니면 적대적인가?"** 입니다.

### 2.1 `pure_investment` (단순 투자)

**정의**: 단순히 가격 상승 차익을 노린 보유. 회사 운영이나 이사회에 개입할 의도 없음.

**핵심 신호어**:
- "for investment purposes only"
- "no current plans or proposals" / "no present intention"
- "review the investment from time to time" — 단순 검토 표현
- "may buy or sell additional shares depending on market conditions" — 거래 의도만

**예시 텍스트**:
> "The Reporting Persons acquired the Common Stock for investment purposes. The Reporting Persons have no current plans or proposals which relate to or would result in any of the actions specified in clauses (a) through (j) of Item 4 of Schedule 13D."

→ 라벨: `pure_investment`

### 2.2 `strategic` (전략적 개입)

**정의**: 경영진 / 이사회와 대화하거나 자본 배분, 영업 전략, 합병 등에 영향을 줄 의도. 적대적이지는 않음.

**핵심 신호어**:
- "engage in discussions with management" / "engage with the Board"
- "may recommend changes to capital allocation / strategy / governance"
- "review strategic alternatives"
- "discuss potential transactions" — M&A, divestiture
- 이사 후보 추천 (단, **dialogue 단계** — proxy contest 수준은 hostile)

**예시 텍스트**:
> "The Reporting Persons intend to engage in dialogue with the Issuer's Board of Directors regarding the Issuer's strategy, operations, capital allocation, governance, and other matters. The Reporting Persons may make suggestions and recommendations from time to time."

→ 라벨: `strategic`

### 2.3 `hostile` (적대적)

**정의**: 이사회 교체 demand / proxy contest / 공개 반대 / 비협조적 tender offer 등 명백히 적대적.

**핵심 신호어**:
- "nominate director candidates" + 공식 절차 (proxy 단계 진입)
- "oppose the [merger/sale/transaction]"
- "withhold votes against" / "vote against the slate"
- "publicly criticize the Board"
- "consensual change in Board composition has failed" → proxy fight 으로 전환
- 소송 제기 ("filed a lawsuit against the Board")

**예시 텍스트**:
> "The Reporting Person delivered a notice to the Issuer pursuant to its bylaws nominating five candidates for election to the Issuer's Board of Directors at the upcoming annual meeting. The Reporting Person believes the current Board has failed to act in shareholders' interests and intends to solicit proxies in support of its nominees."

→ 라벨: `hostile`

**경계 사례 (strategic vs hostile)**:
- "may recommend candidates for Board" → **strategic** (제안 단계)
- "delivered formal nomination notice" + "will solicit proxies" → **hostile** (proxy fight 진입)
- 소송 제기 또는 board 와의 dialogue 가 결렬되었다고 명시 → **hostile**

### 2.4 `passive_to_active` (수동→능동 전환)

**정의**: 과거 13G (수동 보유) 로 신고했다가 의도가 바뀌어 13D (능동) 로 다시 신고한 경우. 명시적으로 언급되어야 함.

**핵심 신호어**:
- "previously reported on Schedule 13G"
- "no longer eligible to report on Schedule 13G"
- "the Reporting Persons' intention has changed"

**예시 텍스트**:
> "The Reporting Persons previously reported their beneficial ownership on Schedule 13G. As of the date hereof, the Reporting Persons may no longer report on Schedule 13G as they may engage in dialogue with management..."

→ 라벨: `passive_to_active`

**주의**: 단순히 form 이 SC 13D/A 인 것만으로는 이 라벨이 아닙니다 (그건 13D 의 amendment). 텍스트에 "기존 13G→13D 전환" 명시적 언급이 있어야 합니다.

### 2.5 `unclear` (판단 불가)

**정의**: 텍스트가 너무 짧거나, boilerplate 만 있거나, 본인이 자신 있게 라벨링하기 어려운 경우.

**언제 unclear 를 쓰면 되는지**:
- Item 4 본문이 50자 미만 (예: "Item 4 is hereby amended" 만)
- Cover page 정보만 있고 실질 내용 없음
- 두 라벨 사이 50:50 정도로 모호 — 억지로 한쪽 고르지 말고 unclear 로 표시

**unclear 남용 금지**: 모든 boundary case 를 unclear 로 처리하면 κ 계산 자체가 무의미. 텍스트가 명백히 strategic 또는 hostile 의 신호어 가지면 모호해도 가까운 쪽으로 결정.

---

## 3. 라벨링 절차

1. `D:/vscode/activist-intent-llm/data/oracle_30.md` 파일 열기 (VSCode, 일반 텍스트 에디터, 마크다운 뷰어 다 OK)
2. 위에서부터 30 섹션 순차로 처리. 각 섹션:
   - **Issuer / Filer / Filing date / Accession** 정보 확인 (라벨 결정에 직접 영향 없음, 컨텍스트용)
   - **Item 4 text** 박스 안 텍스트 읽기
   - 가장 부합하는 라벨 결정
3. 섹션 하단의 두 줄 채우기:
   ```
   `your_label: strategic`
   `notes: filer intends to engage in dialogue with Board on capital allocation`
   ```
   - `your_label:` 뒤에 5 라벨 중 정확히 하나 (오타 주의 — `strategic` 로 통일)
   - `notes:` 는 선택사항. 결정 근거 한 줄 적으면 디버깅 시 유용
4. 30 섹션 모두 끝내고 저장

## 4. 채점

라벨러 작업 끝나면:
```bash
cd D:/vscode/activist-intent-llm
uv run python scripts/score_oracle.py
uv run python scripts/triangulate.py    # Opus 200 결과도 결합
```

출력:
- `kappa(human, ensemble)` — Day 3 gate (target ≥ 0.7)
- `kappa(opus, ensemble)` — 강력 LLM judge 기준
- `kappa(human, opus)` — 비전문가 라벨러 vs 강력 LLM judge (도메인 갭 측정)

3개 모두 ≥ 0.7 면 ensemble 신뢰성 확정.

---

## 5. 자주 헷갈리는 케이스

| 본문 어투 | 라벨 | 이유 |
|---|---|---|
| "review investment from time to time and may buy/sell" | pure_investment | 거래 의도만, 운영 개입 X |
| "may engage in discussions with management" | strategic | "may engage" 는 약하지만 운영 개입 의도 명시 |
| "discuss strategic alternatives including potential sale" | strategic | M&A 논의 — 적대적 표현 없으면 strategic |
| "delivered nomination notice" + "intend to solicit proxies" | hostile | proxy fight 진입 |
| "Filed a complaint with [court]" | hostile | 소송 제기 = 명백 적대 |
| "previously reported on 13G ... no longer eligible" | passive_to_active | 명시적 전환 언급 |
| Amendment 인데 본문이 "Items 5 and 7 are amended..." 만 | unclear | Item 4 본문 부재 (inherited 본문이 있어도 별도 판단) |

## 6. 주의사항

- **LLM 예측을 미리 보지 마세요**. `data/oracle_30_keys.json` 은 LLM 예측이 들어있어 anchoring 됩니다. 라벨링 도중에는 절대 열지 마세요.
- **일관성이 키**. 30건 동안 같은 신호어는 같은 라벨로 처리. 도중에 기준이 흔들렸다 싶으면 처음 5-10건 재검토.
- **모르면 unclear 가 아니라 가장 가까운 라벨**. 단, 본문이 정말 비어있을 때만 unclear.
- **시간**: 한 건당 1-2분 권장. 너무 오래 고민하지 말고 직관 라벨링 — 일관성이 정확도보다 중요.

질문 있으면 프로젝트 owner 에게 문의.
