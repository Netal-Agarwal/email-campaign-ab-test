"""Tests for the sample-size helpers, checked against the textbook formula."""

import math

import numpy as np
import pytest
from scipy import stats

from power_utils import (enrolment_months, minimum_detectable_effect,
                         required_sample_size, split_to_ratio)


def cohens_h_n_per_group(p0, p1, alpha=0.05, power=0.80):
    """Equal groups, Cohen's h. Each group's 2*asin(sqrt(p)) has variance 1/n,
    so the DIFFERENCE has variance 2/n: n = 2 * ((z_alpha/2 + z_power) / h)^2."""
    h = 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p0))
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return 2 * (z / h) ** 2


def classic_n_per_group(p0, p1, alpha=0.05, power=0.80):
    """The classic two-proportion formula (no arcsine), an independent check."""
    p_bar = (p0 + p1) / 2
    z_a, z_b = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    top = z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return (top / (p1 - p0)) ** 2


def test_split_to_ratio():
    assert split_to_ratio(0.5) == pytest.approx(1.0)
    assert split_to_ratio(0.8) == pytest.approx(0.25)
    with pytest.raises(ValueError):
        split_to_ratio(1.0)


def test_equal_split_matches_cohens_h_formula():
    res = required_sample_size(0.10, 0.02)
    expected = cohens_h_n_per_group(0.10, 0.12)
    # statsmodels' exact two-sided power adds a tiny term; allow 1 customer
    assert abs(res["n_treatment"] - math.ceil(expected)) <= 1
    assert res["n_control"] == res["n_treatment"]


def test_close_to_classic_two_proportion_formula():
    # Different approximation, so allow 2%
    res = required_sample_size(0.014, 0.01)
    assert res["n_treatment"] == pytest.approx(classic_n_per_group(0.014, 0.024), rel=0.02)


def test_unequal_split_needs_more_in_total():
    # Variance term is 1/n1 + 1/n2. With n2 = r*n1 this equals 2/n_equal when
    # n1 = n_equal * (1 + 1/r) / 2. For 80/20 (r = 0.25): n1 = 2.5 * n_equal.
    equal = required_sample_size(0.014, 0.01, treatment_share=0.5)
    uneven = required_sample_size(0.014, 0.01, treatment_share=0.8)
    assert uneven["n_treatment"] == pytest.approx(2.5 * equal["n_treatment"], rel=0.002)
    assert uneven["n_total"] > equal["n_total"]


def test_bigger_effect_needs_fewer_customers():
    small = required_sample_size(0.014, 0.005)["n_total"]
    large = required_sample_size(0.014, 0.05)["n_total"]
    assert large < small


def test_mde_round_trip():
    # The MDE for the sample size we computed should be the MDE we asked for
    n = required_sample_size(0.014, 0.01, treatment_share=0.8)
    mde = minimum_detectable_effect(0.014, n["n_total"], treatment_share=0.8)
    assert mde["mde_abs"] == pytest.approx(0.01, abs=2e-5)


def test_rejects_impossible_rates():
    with pytest.raises(ValueError):
        required_sample_size(0.99, 0.05)


def test_enrolment_months():
    assert enrolment_months(5000, 2500) == pytest.approx(2.0)
    assert np.isfinite(enrolment_months(1, 3))
