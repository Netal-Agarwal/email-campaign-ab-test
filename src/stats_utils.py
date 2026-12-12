"""Small, reusable statistics helpers.

Kept free of database or file code so they are easy to test with pytest
on tiny made-up inputs (Phase 4 adds more helpers and the tests).
"""

import numpy as np
from scipy import stats
from statsmodels.stats.multitest import multipletests

Z_95 = stats.norm.ppf(0.975)  # about 1.96: how many SEs a 95% interval spans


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


# ---------------------------------------------------------------
# Phase 4: comparing two groups
# ---------------------------------------------------------------

def two_proportion_ztest(x_a: int, n_a: int, x_b: int, n_b: int) -> dict:
    """Compare two rates, e.g. conversion in Mens E-Mail (a) vs No E-Mail (b).

    x = number of successes (visits, conversions), n = group size.
    - The test uses the POOLED rate: under "no difference" both groups
      share one true rate, so we estimate it from both groups together.
    - The confidence interval uses each group's OWN rate, because there
      we are describing the difference we actually observed.
    """
    p_a, p_b = x_a / n_a, x_b / n_b
    diff = p_a - p_b

    p_pool = (x_a + x_b) / (n_a + n_b)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b))
    z = diff / se_pool
    p_value = 2 * stats.norm.sf(abs(z))  # two-sided

    se_diff = np.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)

    # Relative lift CI via the log of the ratio p_a / p_b (a standard
    # "risk ratio" interval); the log scale makes the interval behave better
    # (only defined when both groups have at least one success)
    if x_a > 0 and x_b > 0:
        se_log_ratio = np.sqrt((1 - p_a) / (n_a * p_a) + (1 - p_b) / (n_b * p_b))
        log_ratio = np.log(p_a / p_b)
        rel_lift = p_a / p_b - 1
        rel_low = np.exp(log_ratio - Z_95 * se_log_ratio) - 1
        rel_high = np.exp(log_ratio + Z_95 * se_log_ratio) - 1
    else:
        rel_lift = rel_low = rel_high = float("nan")

    return {
        "rate_a": p_a,
        "rate_b": p_b,
        "abs_diff": diff,
        "abs_ci_low": diff - Z_95 * se_diff,
        "abs_ci_high": diff + Z_95 * se_diff,
        "rel_lift": rel_lift,
        "rel_ci_low": rel_low,
        "rel_ci_high": rel_high,
        "statistic": z,
        "p_value": p_value,
    }


def welch_ttest(a, b) -> dict:
    """Difference in means (a - b) with Welch's t-test.

    Welch does not assume the two groups have equal variance, which suits
    spend: emailed groups have more buyers, so their spend varies more.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    var_a, var_b = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = np.sqrt(var_a + var_b)
    diff = a.mean() - b.mean()

    # Welch-Satterthwaite degrees of freedom
    dof = (var_a + var_b) ** 2 / (var_a ** 2 / (len(a) - 1) + var_b ** 2 / (len(b) - 1))
    t_stat = diff / se
    p_value = 2 * stats.t.sf(abs(t_stat), dof)
    t_crit = stats.t.ppf(0.975, dof)

    return {
        "mean_a": a.mean(),
        "mean_b": b.mean(),
        "abs_diff": diff,
        "abs_ci_low": diff - t_crit * se,
        "abs_ci_high": diff + t_crit * se,
        "rel_lift": a.mean() / b.mean() - 1,
        "statistic": t_stat,
        "dof": dof,
        "p_value": p_value,
    }


def bootstrap_means(values, n_boot: int, rng: np.random.Generator,
                    chunk_size: int = 500) -> np.ndarray:
    """Resample a group with replacement n_boot times; return each resample's mean.

    Done in chunks so memory stays small (21k customers x 10k resamples
    at once would need gigabytes).
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    means = np.empty(n_boot)
    for start in range(0, n_boot, chunk_size):
        size = min(chunk_size, n_boot - start)
        idx = rng.integers(0, n, size=(size, n))  # random row numbers
        means[start:start + size] = values[idx].mean(axis=1)
    return means


def bootstrap_diff_ci(boot_means_a: np.ndarray, boot_means_b: np.ndarray) -> dict:
    """95% percentile interval for mean(a) - mean(b) from bootstrapped means.

    The groups are independent, so pairing resample i of a with
    resample i of b gives one draw of the difference.
    """
    diffs = boot_means_a - boot_means_b
    rel = boot_means_a / boot_means_b - 1
    low, high = np.percentile(diffs, [2.5, 97.5])
    rel_low, rel_high = np.percentile(rel, [2.5, 97.5])
    return {"boot_ci_low": float(low), "boot_ci_high": float(high),
            "boot_rel_ci_low": float(rel_low), "boot_rel_ci_high": float(rel_high)}


def holm_adjust(p_values) -> np.ndarray:
    """Holm correction for running several tests at once.

    Sort p-values from smallest; multiply the smallest by m, the next by
    m-1, and so on, never letting an adjusted value drop below the one
    before it. Controls the chance of even one false positive in the family.
    """
    _, adjusted, _, _ = multipletests(p_values, method="holm")
    return adjusted


def bh_adjust(p_values) -> np.ndarray:
    """Benjamini-Hochberg correction.

    Gentler than Holm: instead of guarding against even one false positive,
    it controls the expected SHARE of false positives among the results we
    call significant (the false discovery rate). Common for exploratory work.
    """
    _, adjusted, _, _ = multipletests(p_values, method="fdr_bh")
    return adjusted


def email_economics(lift_per_customer: float, cost_per_email: float,
                    gross_margin: float) -> dict:
    """Turn an uplift in spend per customer into money per 1,000 emails.

    lift_per_customer: extra revenue per emailed customer vs not emailing.
    cost_per_email and gross_margin are ASSUMPTIONS, not data.
    """
    revenue_per_1000 = lift_per_customer * 1000
    gross_profit_per_1000 = revenue_per_1000 * gross_margin
    cost_per_1000 = cost_per_email * 1000
    net_per_1000 = gross_profit_per_1000 - cost_per_1000
    return {
        "incremental_revenue_per_1000": revenue_per_1000,
        "incremental_gross_profit_per_1000": gross_profit_per_1000,
        "email_cost_per_1000": cost_per_1000,
        "net_profit_per_1000": net_per_1000,
        # Highest cost per email at which sending still pays for itself
        "breakeven_cost_revenue_basis": lift_per_customer,
        "breakeven_cost_margin_basis": lift_per_customer * gross_margin,
        # ROI = net gain / money spent on emails
        "roi": net_per_1000 / cost_per_1000 if cost_per_1000 else float("nan"),
    }
