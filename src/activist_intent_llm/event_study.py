"""Cumulative abnormal return (CAR) calculation around 13D/13G filing dates.

FF3-adjusted target CAR over a configurable horizon (default 0..60 days
post-filing). The expected-return model is fit on a pre-event estimation
window (default day -250..-10) so the event window itself doesn't leak into
the model.

Same-SIC peer basket: deferred — requires CUSIP→SIC mapping not yet wired
through the data layer. `car_peer_basket` stays at NaN for now.

Stratification (filer_type, intent_label, label×filer_type) is the paper's
main result table — the structure encodes the labeler critique that filer
identity matters more than text alone.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import mean, stdev
from typing import Iterable

import numpy as np
import pandas as pd

from .returns_data import issuer_to_ticker, merged_returns


@dataclass
class CARResult:
    target_cik: str
    filing_date: str
    horizon_days: int
    car_target: float
    car_peer_basket: float
    n_peers: int
    method: str  # "ff3" | "raw" | "capm"
    # Stratification keys — populated by callers that join on chains.FilingRecord.
    filer_cik: str = ""
    filer_type: str = "unknown"   # activist | passive | corporate | unknown
    intent_label: str = "unclear"  # 5-class
    ensemble_disagreement: float = 0.0
    ensemble_confidence: float = 0.0


@dataclass
class StratumSummary:
    key: str
    n: int
    car_mean: float
    car_std: float
    car_peer_mean: float


EST_WINDOW_START_DAYS = 250  # trading days before filing
EST_WINDOW_END_DAYS = 10     # exclude last 10 trading days before filing
MIN_EST_OBS = 60             # minimum observations to fit FF3 reliably


def _to_date(d: str | date) -> date:
    if isinstance(d, date):
        return d
    return datetime.strptime(d, "%Y-%m-%d").date()


def _fit_ff3(est_window: pd.DataFrame) -> dict:
    """OLS: excess_ret = a + b1*Mkt-RF + b2*SMB + b3*HML + e.

    Returns coefficients (a, b1, b2, b3) for predicting expected return.
    """
    if len(est_window) < MIN_EST_OBS:
        raise ValueError(f"too few estimation obs: {len(est_window)} < {MIN_EST_OBS}")
    y = est_window["excess_ret"].values
    X = np.column_stack([
        np.ones(len(est_window)),
        est_window["Mkt-RF"].values,
        est_window["SMB"].values,
        est_window["HML"].values,
    ])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    return {"alpha": float(coef[0]), "b_mkt": float(coef[1]),
            "b_smb": float(coef[2]), "b_hml": float(coef[3])}


def _expected_return(row: pd.Series, coef: dict) -> float:
    """Predicted excess return + RF gives total expected return."""
    pred_excess = (
        coef["alpha"]
        + coef["b_mkt"] * row["Mkt-RF"]
        + coef["b_smb"] * row["SMB"]
        + coef["b_hml"] * row["HML"]
    )
    return pred_excess + row["RF"]


def compute_car(
    issuer_name_norm: str,
    filing_date: str | date,
    *,
    horizon_days: int = 60,
    filer_cik: str = "",
    filer_type: str = "unknown",
    intent_label: str = "unclear",
    target_cik: str = "",
) -> CARResult:
    """FF3-adjusted target CAR over [day 0, +horizon_days] post-filing.

    Returns a CARResult with car_target populated; car_peer_basket = NaN
    until peer construction is wired (requires CUSIP→SIC mapping).
    """
    fdate = _to_date(filing_date)
    ticker = issuer_to_ticker(issuer_name_norm)
    if not ticker:
        raise LookupError(f"no ticker mapping for issuer '{issuer_name_norm}'")

    # Need price data covering both estimation window and event window.
    # Padding: estimation needs ~365 calendar days, event window 90 calendar days.
    start = fdate - timedelta(days=int(EST_WINDOW_START_DAYS * 1.7))
    end = fdate + timedelta(days=int(horizon_days * 1.7))
    df = merged_returns(ticker, start=start, end=end)
    if df.empty:
        raise LookupError(f"no return data for {ticker} around {fdate}")

    # Trading-day boundaries
    df = df.sort_index()
    on_or_after = df.index >= pd.Timestamp(fdate)
    if not on_or_after.any():
        raise LookupError(f"no trading days on/after {fdate} for {ticker}")
    event_start_idx = int(np.argmax(on_or_after))  # first True
    est_end_idx = max(0, event_start_idx - EST_WINDOW_END_DAYS)
    est_start_idx = max(0, est_end_idx - EST_WINDOW_START_DAYS + EST_WINDOW_END_DAYS)
    est_window = df.iloc[est_start_idx:est_end_idx]
    if len(est_window) < MIN_EST_OBS:
        raise ValueError(f"estimation window too short for {ticker}@{fdate}: {len(est_window)}")

    coef = _fit_ff3(est_window)

    event_end_idx = min(len(df), event_start_idx + horizon_days)
    event_window = df.iloc[event_start_idx:event_end_idx]
    if event_window.empty:
        raise ValueError(f"event window empty for {ticker}@{fdate}")

    abnormal = event_window["ret"] - event_window.apply(
        lambda r: _expected_return(r, coef), axis=1
    )
    car = float(abnormal.sum())

    return CARResult(
        target_cik=target_cik,
        filing_date=fdate.isoformat(),
        horizon_days=horizon_days,
        car_target=car,
        car_peer_basket=float("nan"),  # peer basket pending CUSIP→SIC wiring
        n_peers=0,
        method="ff3",
        filer_cik=filer_cik,
        filer_type=filer_type,
        intent_label=intent_label,
    )


def _summarize(rows: list[CARResult], key: str) -> StratumSummary:
    if not rows:
        return StratumSummary(key=key, n=0, car_mean=0.0, car_std=0.0, car_peer_mean=0.0)
    targets = [r.car_target for r in rows]
    peers = [r.car_peer_basket for r in rows]
    return StratumSummary(
        key=key,
        n=len(rows),
        car_mean=mean(targets),
        car_std=stdev(targets) if len(targets) > 1 else 0.0,
        car_peer_mean=mean(peers),
    )


def stratify_by_filer_type(results: Iterable[CARResult]) -> dict[str, StratumSummary]:
    """Group CARs by filer_type and summarize.

    Reporting hierarchy in the paper:
      activist  → headline result
      passive   → context / comparison
      corporate → appendix only
      unknown   → diagnostics (should be empty after filer-ontology pass)
    """
    buckets: dict[str, list[CARResult]] = defaultdict(list)
    for r in results:
        buckets[r.filer_type].append(r)
    return {k: _summarize(v, k) for k, v in buckets.items()}


def stratify_by_label_x_filer_type(
    results: Iterable[CARResult],
) -> dict[tuple[str, str], StratumSummary]:
    """Interaction table: (intent_label, filer_type) → summary.

    This is the table the paper's main contribution sits on:
    `(hostile, activist)` should drive most of the alpha; `(strategic, passive)`
    should be ~null. If the cells don't separate, the intent classifier is
    not adding signal beyond filer identity.
    """
    buckets: dict[tuple[str, str], list[CARResult]] = defaultdict(list)
    for r in results:
        buckets[(r.intent_label, r.filer_type)].append(r)
    return {k: _summarize(v, f"{k[0]}|{k[1]}") for k, v in buckets.items()}
