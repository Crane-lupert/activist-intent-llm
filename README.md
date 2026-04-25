# activist-intent-llm (Project Y)

**Scope**: 10-14 days | **Status**: scaffolding | **Target HF Pod**: Event-driven (Millennium, Point72, Citadel)

## What this is

Event-driven alpha from SEC Schedule 13D/13G "Item 4. Purpose of Transaction" section via multi-LLM intent classification. Includes pre/post 2024-02 SEC rule-tightening regime comparison. Extends Brav-Jiang-Partnoy-Thomas 2008 (presence-only) with intent-specific analysis.

Full execution plan + advance gates + abandon criteria: [`CLAUDE.md`](CLAUDE.md)

## Install

```powershell
cd D:/vscode/activist-intent-llm
uv venv
uv pip install -e .
uv pip install -e D:/vscode/portfolio-coordination/shared-utils
copy .env.example .env
```

## Day 1 시작

1. `portfolio-coordination` daemon 가동 확인
2. `src/activist_intent_llm/pipeline.py` 스캐폴드 + SEC queue 에 13D/13G 요청 등록 (2014-2024)
3. Item 4 parsing heuristic 첫 draft (SGML/HTML → text)

## 규칙

- SEC 직접 호출 금지 — `shared_utils.sec_client`
- OpenRouter 호출 = `OpenRouterClient(project="Y")`
- 매일 08:00 / 20:00 KST 체크포인트
- α pilot 생존 시 appendix branch 로 merge (Day 3 이후)

자세한 하네스: [`CLAUDE.md`](CLAUDE.md)
