"""Rigor-pass utilities — Day 6-7 work.

Stub signatures only on Day 1 so callers can plan downstream tables.
Implements: Benjamini-Hochberg FDR, Deflated Sharpe Ratio, filing-level
cluster bootstrap, contamination/name-mask audit harness.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FDRResult:
    p_values: list[float]
    q_values: list[float]
    rejected: list[bool]
    alpha: float


def benjamini_hochberg(p_values: list[float], alpha: float = 0.05) -> FDRResult:
    raise NotImplementedError("stats.benjamini_hochberg: Day 6 deliverable")


def deflated_sharpe(sharpe: float, n_trials: int, n_obs: int, skew: float, kurt: float) -> float:
    raise NotImplementedError("stats.deflated_sharpe: Day 6 deliverable")


def cluster_bootstrap(
    returns_by_filing: dict[str, list[float]],
    *,
    n_resamples: int = 5000,
    seed: int = 0,
) -> tuple[float, float]:
    """Return (lo_95, hi_95) CI of mean return, clustered by filing id."""
    raise NotImplementedError("stats.cluster_bootstrap: Day 6 deliverable")
