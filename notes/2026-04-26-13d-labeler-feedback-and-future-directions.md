# 13D Intent Labeling — Labeler Interaction + Future Directions

- **Date**: 2026-04-26
- **Repo of origin**: `activist-intent-llm` (Project Y)
- **Status**: Draft for cross-repo audit. Move to `D:/vscode/meta-harness/audits/`
  after review.
- **Trigger**: A domain-aware labeler started working on the 30-item oracle
  set ([data/oracle_30.md](../data/oracle_30.md)) and produced feedback that
  reshapes both this repo's analysis architecture and the design of future
  signal-extraction projects.

---

## 1. Labeler interaction summary

The labeler raised five substantive critiques in conversation while preparing
to fill in the form. Their intuition mapped cleanly to recent academic
findings (Brav-Jiang-Partnoy-Thomas 2008, Bebchuk-Brav-Jiang 2015).

### 1.1 "13G's Item 4 is different from 13D's Item 4"

**Surface**: confused why an externally-viewed 13G didn't show purpose text.

**Underlying**: documentation labelled "13D/13G" without distinguishing that
13G's Item 4 is "Ownership" (numeric), not "Purpose of Transaction".

**Fix applied**: [LABELER_GUIDE.md](../data/LABELER_GUIDE.md) header rewritten
to "Schedule **13D** Intent" with explicit warning. Form contains only SC 13D
(6) + SC 13D/A (24); 13G excluded by `EXCLUDE_FORMS` in
[ensemble_probe_v2.py](../scripts/ensemble_probe_v2.py).

**Lesson for future repos**: when human labelers touch SEC schemas, distinguish
form variants in every artifact name + heading. SEC's "Schedule X" naming
collides with "Item X" naming and creates false transitivity.

### 1.2 "Filename 'oracle' is confusing — Oracle Corp?"

ML jargon collision with corporate name. `oracle_30.md` →
`gold_30.md` / `human_labels_30.md` rename pending if the labeler stays
confused (offered, not yet applied). Lesson: avoid ML jargon
(`oracle`, `gold`, `silver`, `champion`, `challenger`) in artifacts that
domain experts (non-ML) will open. Prefer literal names:
`human_labels_30.md`, `judge_labels_200.md`, `model_labels_full.md`.

### 1.3 "Boilerplate 'may engage' is a noise label, only explicit hostile is signal"

Cite: Brav et al. 2008 found activist CARs concentrated in proxy-contest /
board-change cases. Soft engagement language is mostly legal hedging.

**Methodology absorbs this** via:
- Per-label CAR (hostile vs strategic vs pure_investment) — already in plan.
- Confidence-weighted portfolio — `classify_ensemble.mean_confidence` already
  computed.
- Disagreement-inverse-weighted portfolio — `classify_ensemble.disagreement`
  already computed.

**New addition**: ask the labeler to flag boilerplate vs substantive in the
`notes:` field. Sub-stratification of `strategic` into
`strategic_substantive` and `strategic_boilerplate` becomes a robustness
table in the paper.

### 1.4 "Binary signal would be enough — this is sub-signal anyway"

Methodologically valid but undermines the differentiation vs prior art
(Brav 2008 was presence-only; Y's contribution is intent-specific).

**Decision**: keep 5-class as primary; report binary
`(hostile + strategic_substantive) vs other` as a robustness check. Reverse
mapping (5→2) is trivial; (2→5) is impossible, so the 5-class oracle data
remains the more general resource.

### 1.5 "Filer type matters more than text — financial firms vs ordinary corps"

**Strongest critique**. Ordinary corporations file 13D for M&A pre-stages,
joint ventures, supply-chain consolidation — completely different intent
distribution from activist hedge funds. Mixing them is noise injection.

**Status**: [src/activist_intent_llm/seed_filers.py](../src/activist_intent_llm/seed_filers.py)
already tags each CIK as `activist` or `passive`. **The tag is currently not
used in any analysis path**. This is a dropped-on-the-floor feature.

**Action items in Y**:
- Add `filer_type` to the per-filing output schema (sec_fetch / metadata
  pass-through).
- Day 4-5 event study must report CARs **stratified by filer_type** (and
  ideally `filer_type × intent` interaction terms, n permitting).
- Filter the analysis universe to financial-firm filers as the headline
  result; report ordinary-corp filers as a separate appendix table.

**Lesson for future repos**: every signal that reads SEC submissions should
have a "filer ontology" step before any LLM call — classify the filer
(activist hedge fund / passive index fund / corporate / other) so downstream
analysis can stratify or filter. This belongs in `shared_utils` as
`shared_utils.filer_ontology` (open coordination ticket).

### 1.6 "Use the LLM as narrative summarizer, not classifier"

Latest message:

> 차라리 13D 공시가 올라오면 item4 내용을 그냥 판단하지말고 서술형이니
> 그걸 핵심내용만 요약해서 보내달라해 직관적으로. 일반 회사가 산건 제끼고
> 금융사들이 산거 기준으로해서.

Restates as architectural prescription:

1. Trigger: new 13D filing posted by a financial-firm filer (filter at
   ingestion, not after).
2. Generate: an LLM-summarized narrative ("Filer X took a 6.2% stake in
   Issuer Y. They cite governance concerns and propose three new
   directors. This is consistent with their pattern of 6 prior campaigns
   averaging 14% CAR.").
3. Deliver: pushed as a real-time analyst-style report, not aggregated into
   a cross-sectional factor.

This is **not the same project as Y**. Y is "cross-sectional factor from
intent classification, validated against academic prior art". The narrative
agent is a separate product. They can share infrastructure (seed filer list,
parsing, `shared_utils.openrouter_client`) but their output schemas and
deliverables differ.

**Where to fit it**:
- As a **closing slide / future-work section** in Y's paper / interview
  demo: "The classifier developed here could be extended into a real-time
  narrative-report agent triggered by qualifying 13D filings."
- As a **new project candidate** in `meta-harness/audits/`: see Section 4.

---

## 2. Implications for **Project Y** (this repo, in-flight)

These are absorbed into the current execution plan without schema rewrites.

### 2.1 Immediate — affects code now

| Change | File | Effort |
|---|---|---|
| Add `filer_type` to FilingMetadata + propagate through `chains.py` | [metadata.py](../src/activist_intent_llm/metadata.py) | small |
| `event_study.py` reports CARs stratified by `filer_type` | [event_study.py](../src/activist_intent_llm/event_study.py) | medium |
| Default analysis universe = `filer_type=='activist'`; ordinary-corp 13Ds → appendix | new wrapper in event_study | small |
| Robustness section in paper: binary `(hostile + strategic_substantive)` | day 6-7 rigor pass | small |

### 2.2 Pending — depends on labeler output

Once the 30 oracle labels arrive with `notes:` flagging boilerplate vs
substantive on the strategic class, fit a small classifier (or just use
keyword features: presence of specific demands, named directors, deadlines)
to split strategic into two sub-labels. Treat it as a feature-engineering
step on top of the LLM output, not a re-prompt.

### 2.3 Out of scope but recorded

- ETF mechanical-buying pressure signal (passive 13G + ETF inclusion).
- Real-time narrative agent.
- Active-vs-passive detection by filer behavior (independent classification
  from CIK heuristics).

---

## 3. Implications for **other repos** in the portfolio

### 3.1 sec-comment-letter-alpha (Project X)

Same architectural lesson as 1.5. X works with UPLOAD/CORRESP filings —
filer type is always SEC vs the named issuer. But the **issuer's
characteristics** (large-cap vs small-cap, sector, prior letter history)
play the analogous role. X should:
- Tag each issuer with `industry`, `market_cap_bucket`, `prior_letter_count`.
- Stratify CAR by these tags before reporting topic × severity tables.

### 3.2 factor-zoo-decay-audit (Project Factor)

Less direct relevance. Factor decay measurement doesn't have a "filer" axis.
But the meta-lesson — **stratify before aggregating; do not let LLM output
become the only feature** — does apply when the project ingests
factor-construction text from SSRN abstracts. Tag papers by author seniority
/ journal tier / publication year before correlating with realized decay.

### 3.3 sin-controversy-pilot (Project α)

Same lesson, sharper application. Controversy headlines have a "publisher"
axis (Reuters vs niche blog vs press release) that maps directly to filer
type. α should tag headline source tier before computing controversy
scores.

### 3.4 portfolio-coordination

Open ticket: **`shared_utils.filer_ontology`** module. Single source of
truth for "is this CIK an activist hedge fund / passive index manager /
corporate / asset manager / other". Used by Y, candidate-future-repos
(narrative agent), and potentially X (when it wants filer-side context for
correspondence chains). Signature sketch:

```python
from shared_utils.filer_ontology import classify_filer
classify_filer(cik="0001037389") # → FilerOntology(kind="activist_hedge_fund", aum=..., founded=...)
```

Implementation: hand-curated CSV for top 200 filers + heuristic fallback
(name regex: "Capital", "Partners", "Management" → fund; "Inc", "Corp"
→ corporate; "Vanguard", "BlackRock", "State Street" → passive).

---

## 4. Future repo candidates

### 4.1 `13d-narrative-agent` (proposed)

Real-time agent that turns each new 13D filing by a qualifying filer into a
push notification with a structured narrative report.

**Why a separate repo**: orthogonal deliverable (push-notification product
vs cross-sectional factor paper). Different evaluation metric (latency +
report quality vs Sharpe + κ). Different hosting (event-driven Lambda /
RSS poller vs Streamlit dashboard). Different audience (PM/trader vs
academic reviewer).

**MVP architecture**:
1. SEC EDGAR RSS poller (filer-side, 50 activist CIKs).
2. On new 13D: pull filing, extract Item 4 via [Y's parse.py](../src/activist_intent_llm/parse.py).
3. LLM (Claude Opus / Sonnet) → structured narrative
   `{tldr, filer_history, target_thesis, prior_pattern, risk_flags}`.
4. Push to email / Slack / Telegram.

**Reuses from Y**: seed filer CIKs, parse logic, metadata extraction,
shared_utils client. **New work**: narrative-report prompt design,
push-notification adapter, latency measurement, optional ranking
(which filings warrant push, which are routine).

**Effort estimate**: 5-7 days (post-Y completion, reusing Y's parsing).

### 4.2 `etf-flow-pressure-signal` (proposed, off-Y-scope)

The labeler's passive-fund-5%+-as-mechanical-pressure idea, properly
isolated. Hypothesis: when a passive fund crosses 5% in a stock around the
same window an ETF holding that stock has high inflow, there's mechanical
buying pressure → short-horizon return predictability.

**Why a separate repo**: this is a market-microstructure signal, not an
intent-classification signal. Wrong tool family.

**MVP scope**: 13G filings (passive disclosures) joined with ETF
constituent + flow data (Bloomberg / Refinitiv). Predict 5-day forward
return after 13G filing where filer is a major ETF sponsor.

---

## 5. Cross-cutting principles (for meta-harness audit)

1. **Stratify before aggregating**. Any LLM-derived score (topic,
   intent, controversy, sentiment) is ratio-noise on top of an unobserved
   stratum (filer type, issuer size, source tier). Always tag the
   stratum first.

2. **Separate "judge" output from "narrative" output**. A categorical
   label is a quantitative aggregate. A narrative summary is a qualitative
   trigger. They serve different consumers (researcher vs PM) and need
   different evaluation (κ vs latency + reader satisfaction). Architecting
   them as the same pipeline is a category error.

3. **5-class is sub-binary plus more**. Categorical labels with more
   classes can always be coarsened to binary; the reverse loses
   information. Default to the finer grain in raw output, do binary
   coarsening as a presentation choice.

4. **Domain expert ≠ ML expert**. ML jargon (`oracle`, `gold`, `silver`)
   confuses domain labelers. Use literal names in artifacts they touch.

5. **Most LLM-classification "alpha" is right-tail concentrated**.
   Boilerplate is the median; signal is the extreme. Confidence-weighting
   and disagreement-filtering are not optional flourishes — they are the
   point. Without them, the average effect is noise.

---

## 6. Action register (snapshot)

| ID | Item | Owner | Repo |
|---|---|---|---|
| Y-1 | Add `filer_type` to FilingMetadata, propagate to event study | claude (Y session) | activist-intent-llm |
| Y-2 | Day 5 event study: CARs stratified by filer_type | claude (Y session) | activist-intent-llm |
| Y-3 | Filter primary analysis to financial-firm filers; ordinary-corp → appendix | claude (Y session) | activist-intent-llm |
| Y-4 | After labeler returns: split strategic into substantive/boilerplate via `notes:` | claude (Y session) | activist-intent-llm |
| Y-5 | Paper closing: "trigger for narrative-report agent" framing | claude (Y session) | activist-intent-llm |
| X-1 | Stratify CAR by issuer (industry/cap/prior letters) before topic × severity tables | (X session) | sec-comment-letter-alpha |
| C-1 | New `shared_utils.filer_ontology` module | (coord session) | portfolio-coordination |
| F-1 | New repo proposal: `13d-narrative-agent` | user | meta-harness |
| F-2 | New repo proposal: `etf-flow-pressure-signal` | user | meta-harness |
| M-1 | Cross-cutting principles → meta-harness lessons-learned doc | user | meta-harness |
