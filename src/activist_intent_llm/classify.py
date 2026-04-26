"""LLM intent classification for 13D/13G Item 4 text.

Day 1: single-model dry-run path (`classify_one`).
Day 2-3: 3-model ensemble + disagreement (filled in later, signature stable).

Schema:
  - intent_label: pure_investment | strategic | hostile | passive_to_active | unclear
  - confidence:   float 0..1
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Literal

from shared_utils.openrouter_client import OpenRouterClient


IntentLabel = Literal[
    "pure_investment",
    "strategic",
    "hostile",
    "passive_to_active",
    "unclear",
]
LABEL_VALUES: tuple[str, ...] = (
    "pure_investment", "strategic", "hostile", "passive_to_active", "unclear",
)

# Day 1: probed for availability against OpenRouter on 2026-04-25.
# `google/gemma-2-9b-it` and `:free` variant returned 404 — Day 2 will
# refine the ensemble (currently 2 of these 3 are different families,
# satisfying the disagreement-variance design intent).
DEFAULT_MODELS = (
    "anthropic/claude-3.5-haiku",
    "meta-llama/llama-3.3-70b-instruct",
    "openai/gpt-4o-mini",
)


PROMPT_TEMPLATE = """You classify SEC Schedule 13D/13G "Item 4. Purpose of Transaction" text.

Return STRICT JSON: {{"label": <one of [pure_investment, strategic, hostile, passive_to_active, unclear]>, "confidence": <0..1>, "rationale": "<<=200 chars>"}}.

Definitions:
- pure_investment: investment-only language, no operational engagement intent.
- strategic: filer states intent to engage management, suggest changes, discuss strategy/capital allocation.
- hostile: explicit board change demands, public opposition, proxy contest, or unsolicited tender intent.
- passive_to_active: 13G→ 13D conversion language, prior passive holding now active.
- unclear: text is too short / boilerplate-only / cannot tell.

Item 4 text:
---
{text}
---

JSON only. No prose."""


@dataclass
class Classification:
    label: str
    confidence: float
    rationale: str
    model: str
    raw: str


def _parse_json_response(content: str) -> tuple[str, float, str]:
    """Be lenient: strip code fences, find first {...} block."""
    s = content.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.IGNORECASE | re.DOTALL)
    m = re.search(r"\{.*\}", s, re.DOTALL)
    if not m:
        return "unclear", 0.0, "parse_error"
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return "unclear", 0.0, "parse_error"
    label = str(obj.get("label", "unclear")).lower().strip()
    if label not in LABEL_VALUES:
        label = "unclear"
    try:
        conf = float(obj.get("confidence", 0.0))
    except (TypeError, ValueError):
        conf = 0.0
    conf = max(0.0, min(1.0, conf))
    rationale = str(obj.get("rationale", ""))[:200]
    return label, conf, rationale


def classify_one(
    item4_text: str,
    *,
    model: str = DEFAULT_MODELS[0],
    client: OpenRouterClient | None = None,
) -> Classification:
    """Single-model classification (Day 1 dry-run)."""
    client = client or OpenRouterClient(project="Y")
    truncated = item4_text[:8000]
    prompt = PROMPT_TEMPLATE.format(text=truncated)
    resp = client.complete(model=model, prompt=prompt, max_tokens=256, temperature=0.0)
    content = resp["choices"][0]["message"]["content"]
    label, conf, rationale = _parse_json_response(content)
    return Classification(
        label=label, confidence=conf, rationale=rationale, model=model, raw=content
    )


@dataclass
class EnsembleResult:
    per_model: list[Classification]
    majority_label: str
    majority_count: int  # how many models voted for majority_label
    disagreement: float  # normalized Shannon entropy 0..1 (0 = unanimous)
    mean_confidence: float
    weighted_label: str  # confidence-weighted plurality
    n_errors: int  # models that returned parse_error
    error_models: list[str] = field(default_factory=list)


def _shannon_disagreement(labels: list[str]) -> float:
    """Normalised Shannon entropy across labels.

    0 → all models agreed; 1 → maximally split given the number of models.
    Normalised by log(n) where n = number of models, so the metric is
    comparable when ensemble size changes.
    """
    if len(labels) <= 1:
        return 0.0
    counts = Counter(labels)
    total = sum(counts.values())
    h = 0.0
    for c in counts.values():
        p = c / total
        if p > 0:
            h -= p * math.log(p)
    norm = math.log(len(labels))
    return h / norm if norm > 0 else 0.0


def _confidence_weighted_label(per_model: list[Classification]) -> str:
    """Sum confidences per label; return arg-max. Ties → majority_label fallback resolved upstream."""
    weights: dict[str, float] = {}
    for c in per_model:
        weights[c.label] = weights.get(c.label, 0.0) + c.confidence
    if not weights:
        return "unclear"
    return max(weights.items(), key=lambda kv: kv[1])[0]


def classify_ensemble(
    item4_text: str,
    *,
    models: tuple[str, ...] = DEFAULT_MODELS,
    client: OpenRouterClient | None = None,
) -> EnsembleResult:
    """Run all models, aggregate label + disagreement.

    A single model erroring (network/parse failure) is logged and excluded
    from the vote — the ensemble continues so transient failures don't poison
    the entire batch.
    """
    client = client or OpenRouterClient(project="Y")
    per_model: list[Classification] = []
    error_models: list[str] = []
    for m in models:
        try:
            per_model.append(classify_one(item4_text, model=m, client=client))
        except Exception as e:
            error_models.append(f"{m}:{type(e).__name__}")
            continue

    if not per_model:
        return EnsembleResult(
            per_model=[],
            majority_label="unclear",
            majority_count=0,
            disagreement=0.0,
            mean_confidence=0.0,
            weighted_label="unclear",
            n_errors=len(error_models),
            error_models=error_models,
        )

    labels = [c.label for c in per_model]
    counts = Counter(labels)
    majority_label, majority_count = counts.most_common(1)[0]
    disagreement = _shannon_disagreement(labels)
    mean_conf = sum(c.confidence for c in per_model) / len(per_model)
    weighted = _confidence_weighted_label(per_model)
    return EnsembleResult(
        per_model=per_model,
        majority_label=majority_label,
        majority_count=majority_count,
        disagreement=disagreement,
        mean_confidence=mean_conf,
        weighted_label=weighted,
        n_errors=len(error_models),
        error_models=error_models,
    )


def ensemble_to_dict(r: EnsembleResult) -> dict:
    """JSON-friendly serialisation (drops the verbose `raw` LLM response)."""
    return {
        "majority_label": r.majority_label,
        "majority_count": r.majority_count,
        "disagreement": r.disagreement,
        "mean_confidence": r.mean_confidence,
        "weighted_label": r.weighted_label,
        "n_errors": r.n_errors,
        "error_models": r.error_models,
        "per_model": [
            {"model": c.model, "label": c.label, "confidence": c.confidence,
             "rationale": c.rationale}
            for c in r.per_model
        ],
    }
