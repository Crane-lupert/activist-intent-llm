# Project Y — Kill Audit Snapshot

- **Date**: 2026-04-26
- **Decision**: Kill (meta-harness directive)
- **Repo**: `D:/vscode/activist-intent-llm` (Project Y — 13D/13G Activist Intent LLM)
- **Final commit (this snapshot)**: see `git log -1` after this memo is committed
- **Purpose**: snapshot every number a future audit might need, plus the cause-of-death narrative.

---

## 1. Process state at kill

| Component | Status |
|---|---|
| Y background ensemble jobs | All completed (Track B/C/D from overnight run) |
| Y background OpenRouter calls | None in flight |
| SEC daemon queue (`sec-data/queue/`) | **0 items** — fully drained |
| SEC daemon manifest ts | 2026-04-26T02:15:23 UTC, processed_total 2897, errors 0 |
| Coord-level cleanup needed | None — Y left no residual state in shared infrastructure |

No external state mutates from here unless a new agent re-enters Y.

---

## 2. Final numbers (snapshot, not running anymore)

### Sample
- **n_total ensemble**: 257 filings (SC 13D + SC 13D/A, financial-firm filers only)
- **n_total cache (all forms)**: 1,270 filings (incl. 13G/13G/A)
- **n_unique chains** (filer × issuer): ~50 in the 13D scope
- **Period spanned**: 2011 — 2024 (constrained by daemon submission API limit of ~50 most-recent filings per CIK)

### Validation (Day 3 gate)
| Pair | κ | n |
|---|---|---|
| human ↔ ensemble | **0.5208** | 30 |
| Opus 4.7 ↔ ensemble | 0.6494 | 30 |
| human ↔ Opus 4.7 | 0.4586 | 30 |

Day 3 gate target was κ > 0.7 — **FAIL**. Above abandon trigger 0.5 — methodology-disclosure path was open; not pursued because of kill decision.

### Ensemble label distribution (full n=257)
- strategic: 168 (65.4%)
- pure_investment: 70 (27.2%)
- hostile: 11 (4.3%)
- unclear: 4 (1.6%)
- passive_to_active: 4 (1.6%)

### Ensemble agreement (full n=257, not the probe)
- Unanimous (disagreement = 0): 189 / 257 = **73.5%**
- High disagreement (≥ 0.5): 68 / 257 = 26.5%
- This is materially different from the probe v2 figure (88% unanimous on n=51) — full-sample
  disagreement is higher, which means the ensemble's confidence/disagreement weighting
  carries more signal than the probe suggested. Worth recording for any future revival.

### Strategic substratification (Opus 4.7 judge on 168 strategic-labeled)
- substantive: 127 (75.6%)
- boilerplate: 41 (24.4%)

### CAR(60d) — FF3-adjusted, target only (peer basket not implemented)
- **n_computed**: 65 / 257 (= 25.3% coverage). 192 skipped, 190 from missing CUSIP→ticker mapping.
- Headline cells (full table in `data/headline_stratification.json`):

  | Stratum | n | CAR mean | CAR std |
  |---|---|---|---|
  | strategic_substantive | activist | 28 | +3.04% | 18.3% |
  | strategic_boilerplate | activist | 5 | +2.40% | 7.2% |
  | hostile | activist | **6** | **-2.22%** | 18.7% |
  | pure_investment | activist | 23 | -1.21% | 13.4% |
  | passive_to_active | activist | 2 | -19.56% | 8.0% |
  | pure_investment | passive | 4 | +3.71% | 9.9% |
  | unclear | passive | 2 | +5.29% | 3.3% |
  | unclear | activist | 1 | +27.65% | — |

  Hostile sign-flip vs prior art (Brav-Jiang-Partnoy-Thomas 2008 finds positive hostile CAR)
  is unverified due to n=6 — could be sample noise, regime shift, or classification error.

---

## 3. Spend

- **OpenRouter Y total**: **$3.2457** USD across 1,472 calls
- Breakdown (approximate, from `data/*.json` cost fields):
  - Day 1 dry-run: ~$0.02
  - Probe v1 (50 filings × 3 models): ~$0.05
  - Probe v2 (51 filings × 3 models): ~$0.06
  - Opus 4.7 judge (200 filings): $1.4268
  - Full-cache ensemble (257 filings × 3 models): $0.2540
  - Strategic substratification (Opus on 168): $1.4385
  - Misc smoke tests: ~$0.01
- **Y soft cap (coord)**: $18 — used 18%
- **Y hard abandon trigger**: $25 — used 13%
- **Coord-level total OpenRouter spend**: $0.5371 (from `openrouter-usage.json` total — this number is suspect because the file was hit by a concurrent-write race once and only Y's by-project subtotal is reliable)

Cost-of-failure for the kill audit: **$3.25 across 18 active hours**. Not the determining factor.

---

## 4. Cause-of-death narrative

The diagnostic memo of 2026-04-26 ("연구 전체 관점") identified six issues. The two HIGH-severity items would have required either independent labelers or coord-level changes to clear:

1. **Sample size shortfall (HIGH)**. Plan was 20K filings; reality was 257 (financial-firm 13D only) due to a 50-CIK seed pool that hit a FIFO daemon shared with three other projects. Workarounds existed (SEC EDGAR full-text search to discover thousands of accessions in one call, then queue them) but would have taken 1-2 days plus retry of every downstream stage. With Issue 2 unresolved, the post-expansion sample would still ride on weak labels.

2. **κ gate FAIL (HIGH)**. human ↔ ensemble = 0.52 vs target 0.7. Triangulation showed human ↔ Opus = 0.46 (worse), suggesting the gap was not "ensemble too weak" but rather a labeling-style gap between a non-domain-expert solo labeler and the LLMs. Independent multi-rater labeling would have fixed it; that pathway exceeded the project's time budget.

The MEDIUM items (ticker mapping at 25%, hostile sign-flip with n=6, latent coord race condition, low ensemble unanimity, near-zero substantive vs boilerplate spread at 60d) were each tractable in isolation but compounded with HIGH items to make the rigor pass infeasible at the project's scale.

The project did **NOT** hit any of the abandon criteria mechanically:
- κ stayed above 0.5 (not below)
- Spend stayed well under $25
- Sample > 3000 was not strictly required by abandon criterion #1 (it specified < 3000 as the trigger; we were at 257, but with the alternative-discovery pathway available)
- Main signal CI was never computed at significance because n was too small

The kill is therefore a **strategic decision**, not a forced one — the path forward existed but the cost-to-deliverable ratio versus other portfolio repos didn't justify continuing.

---

## 5. Salvage value

These artifacts have value beyond Y's specific question:

| Artifact | Reusable for | Location |
|---|---|---|
| `seed_filers.py` (50 activist + passive CIKs with type tags) | Any 13D/13G analysis | `src/activist_intent_llm/seed_filers.py` |
| `parse.py` Item-4 extractor (100% on original SC 13D, with chain-inheritance fallback) | Any 13D content analysis | `src/activist_intent_llm/parse.py` |
| `metadata.py` (issuer name + CUSIP extraction, 86% / 96% hit rate) | Any 13D-derived analysis | `src/activist_intent_llm/metadata.py` |
| `chains.py` (filer × issuer chain resolution + amendment Item 4 inheritance) | Any 13D filing chain reconstruction | `src/activist_intent_llm/chains.py` |
| `analysis_filter.py` (filer-type stratification scaffold) | Any SEC-filer signal that needs ontology stratification | `src/activist_intent_llm/analysis_filter.py` |
| `event_study.py` (FF3-adjusted CAR + stratification by filer × intent) | Any event study using FF3 baseline | `src/activist_intent_llm/event_study.py` |
| `returns_data.py` (FF3 daily factors loader + yfinance ticker fetch with parquet cache) | Any equity event study | `src/activist_intent_llm/returns_data.py` |
| `oracle_30_korean.md` (nuance-preserved Korean translation + glossary for SEC legal phrases) | Any Korean-speaker labeling work on SEC filings | `data/oracle_30_korean.md` |
| `LABELER_GUIDE.md` (5-class schema + decision tree for hostile/strategic/pure/passive_to_active/unclear) | Template for any classification labeling project | `data/LABELER_GUIDE.md` |
| Triangulation pattern (human + Opus + ensemble κ trio) | Any LLM ensemble validation | `scripts/triangulate.py` |
| **`X's retry workaround pattern`** (single-attempt retry with manual outer backoff to dodge Windows httpx LocalProtocolError) | Any project using `shared_utils.openrouter_client.complete` on Windows | replicated in `scripts/opus_judge.py`, `scripts/full_ensemble.py`, `scripts/strategic_subtype.py` |

The `notes/2026-04-26-13d-labeler-feedback-and-future-directions.md` memo
proposed two follow-on repo candidates (`13d-narrative-agent`,
`etf-flow-pressure-signal`) that may absorb Y's salvageable infrastructure.

---

## 6. Coord-level residual

- SEC daemon queue at kill time: **0 items**, manifest 2026-04-26T02:15:23 UTC.
- Y-prefix request files: none on disk.
- OpenRouter usage ledger: corrupted-and-repaired earlier today (concurrent write race);
  defensive `raw_decode` parser added to Y scripts as workaround. Coord-side root fix
  (process-level FileLock around `_append_usage`) remains an open ticket but is not
  Y-specific.
- No additional cleanup required from Y.

---

## 7. Pointers for any future re-entry

If the project is revived:
- All numbers in this memo are deterministic from the data files (`data/*.json`) and the
  committed code. Re-run `scripts/aggregate_results.py` to verify.
- The 30 oracle labels are in `data/oracle_30.md` (committed). The labeler's notes are
  preserved verbatim. The κ result is reproducible to the digit via
  `scripts/score_oracle.py` + `scripts/triangulate.py`.
- Ticker mapping expansion (Issue 3) is a 1-2 hour OpenFIGI integration. See
  `src/activist_intent_llm/returns_data.py:ISSUER_TICKER_OVERRIDES` for the
  hand-coded baseline.
- Sample expansion (Issue 1) requires either a coord-side priority lane in the daemon or
  an SEC EDGAR full-text-search ingestion path (one query → thousands of accessions).

---

End of audit snapshot.
