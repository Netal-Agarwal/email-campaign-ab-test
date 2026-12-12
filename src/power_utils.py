"""Reusable sample-size helpers for A/B tests on a conversion rate.

Uses statsmodels: proportion_effectsize turns two rates into Cohen's h
(a difference on the arcsine scale, which treats a 1-point lift from 1%
and from 50% fairly), and NormalIndPower solves the power equation.

Group naming: "treatment" = gets the campaign, "control" = hold-out.
statsmodels' `ratio` is nobs2 / nobs1; here nobs1 = treatment and
nobs2 = control, so an 80/20 split has ratio = 0.20 / 0.80 = 0.25.
"""

import math

import numpy as np
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize


def split_to_ratio(treatment_share: float) -> float:
    """80/20 campaign/hold-out (0.8) -> control/treatment ratio 0.25."""
    if not 0 < treatment_share < 1:
        raise ValueError("treatment_share must be between 0 and 1")
    return (1 - treatment_share) / treatment_share


def required_sample_size(baseline: float, mde_abs: float, alpha: float = 0.05,
                         power: float = 0.80, treatment_share: float = 0.5) -> dict:
    """Customers needed to detect an absolute uplift of mde_abs.

    baseline: control conversion rate, e.g. 0.014
    mde_abs:  minimum detectable effect in absolute terms, e.g. 0.01 = +1 point
    Two-sided test. Group sizes are rounded UP to whole customers.
    """
    target = baseline + mde_abs
    if not 0 < baseline < 1 or not 0 < target < 1:
        raise ValueError("baseline and baseline + mde_abs must be between 0 and 1")

    h = proportion_effectsize(target, baseline)
    ratio = split_to_ratio(treatment_share)
    n_treatment = NormalIndPower().solve_power(
        effect_size=h, alpha=alpha, power=power, ratio=ratio, alternative="two-sided")
    n_treatment = math.ceil(n_treatment)
    n_control = math.ceil(n_treatment * ratio)
    return {
        "baseline": baseline, "mde_abs": mde_abs, "target_rate": target,
        "cohens_h": h, "treatment_share": treatment_share,
        "n_treatment": n_treatment, "n_control": n_control,
        "n_total": n_treatment + n_control,
    }


def minimum_detectable_effect(baseline: float, n_total: float, alpha: float = 0.05,
                              power: float = 0.80, treatment_share: float = 0.5) -> dict:
    """Smallest absolute uplift (above baseline) detectable with n_total customers."""
    ratio = split_to_ratio(treatment_share)
    n_treatment = n_total * treatment_share
    h = NormalIndPower().solve_power(
        nobs1=n_treatment, alpha=alpha, power=power, ratio=ratio, alternative="two-sided")
    # Undo Cohen's h: h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p0))
    target = np.sin(h / 2 + np.arcsin(np.sqrt(baseline))) ** 2
    return {"baseline": baseline, "n_total": n_total, "treatment_share": treatment_share,
            "cohens_h": float(h), "target_rate": float(target),
            "mde_abs": float(target - baseline)}


def enrolment_months(n_total: int, monthly_inflow: float) -> float:
    """Months of continuous enrolment to collect n_total eligible customers."""
    return n_total / monthly_inflow
