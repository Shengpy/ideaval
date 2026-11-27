"""Small-sample statistics for conversion rates. Landing-page tests usually have
tens to hundreds of visitors, so point estimates alone are misleading."""

from __future__ import annotations

import math

Z95 = 1.96


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval for k successes out of n, as percentages."""
    if n <= 0:
        return 0.0, 100.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(100 * max(0.0, centre - half), 1), round(100 * min(1.0, centre + half), 1)


def two_proportion_p(k1: int, n1: int, k2: int, n2: int) -> float:
    """Two-sided p-value that two conversion rates differ (pooled z-test)."""
    if n1 <= 0 or n2 <= 0:
        return 1.0
    pooled = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = abs(k1 / n1 - k2 / n2) / se
    return round(math.erfc(z / math.sqrt(2)), 4)


def judge(k: int, n: int, target_pct: float) -> str:
    """Compare an observed rate with a target, accounting for sample size."""
    lo, hi = wilson(k, n)
    if n == 0:
        return "no_data"
    if lo >= target_pct:
        return "pass"
    if hi < target_pct:
        return "fail"
    return "unclear"
