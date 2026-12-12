"""Small, reusable statistics helpers.

Kept free of database or file code so they are easy to test with pytest
on tiny made-up inputs (Phase 4 adds more helpers and the tests).
"""

import numpy as np
from scipy import stats


def srm_test(observed_counts, expected_shares=None) -> dict:
    """Sample Ratio Mismatch check with a chi-square goodness-of-fit test.

    observed_counts: how many units landed in each group, e.g. [100, 98, 102]
    expected_shares: intended split, e.g. [1/3, 1/3, 1/3]; equal split if None.

    A tiny p-value means the split is very unlikely to happen by chance,
    so something may be wrong with how users were assigned or logged.
    """
    observed = np.asarray(observed_counts, dtype=float)
    k = len(observed)
    if expected_shares is None:
        expected_shares = np.full(k, 1 / k)
    expected_shares = np.asarray(expected_shares, dtype=float)
    if not np.isclose(expected_shares.sum(), 1.0):
        raise ValueError("expected_shares must add up to 1")

    expected = expected_shares * observed.sum()
    chi2, p_value = stats.chisquare(observed, f_exp=expected)
    return {
        "observed": observed.astype(int).tolist(),
        "expected": expected.tolist(),
        "chi2": float(chi2),
        "dof": k - 1,
        "p_value": float(p_value),
    }


def standardised_mean_diff(a, b) -> float:
    """(mean_a - mean_b) / pooled standard deviation.

    Unlike a p-value, this does not shrink just because the sample is big,
    so it tells us whether a difference is large enough to matter.
    Works for 0/1 columns too (the mean is then a proportion).
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    pooled_sd = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    diff = a.mean() - b.mean()
    if pooled_sd == 0:
        # Both groups constant: no difference if means match
        return 0.0 if diff == 0 else float("inf")
    return float(diff / pooled_sd)
