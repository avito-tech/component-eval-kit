"""Paired bootstrap confidence intervals for prompt comparisons.

Resample per-case differences with replacement and use percentiles of
the sample means. See tests/offline/EVALUATION_GUIDE.md, section 3.
"""

import random
from typing import Sequence

SEED = 42
SIGNIFICANT_IMPROVEMENT = "SIGNIFICANT IMPROVEMENT"
REGRESSION = "REGRESSION"
NO_SIGNIFICANT_DIFFERENCE = "NO SIGNIFICANT DIFFERENCE"
INSUFFICIENT_DATA = "INSUFFICIENT DATA"
CI_VERDICTS = (SIGNIFICANT_IMPROVEMENT, REGRESSION, NO_SIGNIFICANT_DIFFERENCE, INSUFFICIENT_DATA)


def bootstrap_ci(
    deltas: Sequence[float],
    n_bootstrap: int = 10_000,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Return the mean and interval bounds for paired NEW minus OLD scores.

    Each bootstrap sample contains as many draws as there are pairs.
    The default alpha of 0.05 yields a 95% interval.
    """
    if n_bootstrap < 1:
        raise ValueError("n_bootstrap must be positive")
    n = len(deltas)
    if n == 0:
        # The caller reports insufficient data if a run stopped before pairing.
        return 0.0, 0.0, 0.0
    rng = random.Random(SEED)
    boot_means = sorted(sum(rng.choices(deltas, k=n)) / n for _ in range(n_bootstrap))
    lo_idx = int(n_bootstrap * alpha / 2)
    hi_idx = int(n_bootstrap * (1 - alpha / 2))
    return sum(deltas) / n, boot_means[lo_idx], boot_means[hi_idx]


def verdict(ci_lower: float, ci_upper: float) -> str:
    """Classify the change by the position of the interval relative to zero."""
    if ci_lower > 0:
        return SIGNIFICANT_IMPROVEMENT
    if ci_upper < 0:
        return REGRESSION
    return NO_SIGNIFICANT_DIFFERENCE
