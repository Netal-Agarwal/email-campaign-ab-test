"""Tests for the statistics helpers, using tiny inputs with known answers.

Run from the project folder:  pytest
Where possible we compare against an independent implementation
(scipy / statsmodels) or against a result worked out by hand.
"""

import numpy as np
import pytest
from scipy import stats
from statsmodels.stats.proportion import proportions_ztest

from stats_utils import (bootstrap_diff_ci, bootstrap_means, email_economics,
                         holm_adjust, srm_test, standardised_mean_diff,
                         two_proportion_ztest, welch_ttest)


# ---------- SRM ----------

def test_srm_perfect_split_gives_p_of_one():
    res = srm_test([100, 100, 100])
    assert res["chi2"] == pytest.approx(0.0)
    assert res["p_value"] == pytest.approx(1.0)


def test_srm_flags_a_clearly_uneven_split():
    res = srm_test([1000, 1000, 800])
    assert res["p_value"] < 0.001


def test_srm_rejects_shares_that_do_not_add_up():
    with pytest.raises(ValueError):
        srm_test([10, 10], expected_shares=[0.5, 0.6])


# ---------- Standardised mean difference ----------

def test_smd_is_zero_for_identical_groups():
    assert standardised_mean_diff([1, 2, 3], [1, 2, 3]) == pytest.approx(0.0)


def test_smd_matches_hand_calculation():
    # means 0.5 and 0.75; sample variances 1/3 and 1/4
    # pooled sd = sqrt((1/3 + 1/4) / 2); smd = -0.25 / pooled sd
    expected = -0.25 / np.sqrt((1 / 3 + 1 / 4) / 2)
    assert standardised_mean_diff([0, 0, 1, 1], [0, 1, 1, 1]) == pytest.approx(expected)


# ---------- Two-proportion z-test ----------

def test_ztest_p_value_matches_statsmodels():
    res = two_proportion_ztest(60, 100, 50, 100)
    _, p_sm = proportions_ztest([60, 50], [100, 100])
    assert res["p_value"] == pytest.approx(p_sm)


def test_ztest_confidence_interval_by_hand():
    # se = sqrt(0.6*0.4/100 + 0.5*0.5/100) = sqrt(0.0049) = 0.07
    res = two_proportion_ztest(60, 100, 50, 100)
    assert res["abs_diff"] == pytest.approx(0.10)
    assert res["abs_ci_low"] == pytest.approx(0.10 - 1.959964 * 0.07, abs=1e-6)
    assert res["abs_ci_high"] == pytest.approx(0.10 + 1.959964 * 0.07, abs=1e-6)
    assert res["rel_lift"] == pytest.approx(0.20)  # 0.6 / 0.5 - 1


def test_ztest_relative_ci_contains_point_estimate():
    res = two_proportion_ztest(30, 1000, 20, 1000)
    assert res["rel_ci_low"] < res["rel_lift"] < res["rel_ci_high"]


# ---------- Welch t-test ----------

def test_welch_matches_scipy():
    rng = np.random.default_rng(0)
    a, b = rng.normal(5, 2, 200), rng.normal(4.5, 4, 150)
    res = welch_ttest(a, b)
    t_sp, p_sp = stats.ttest_ind(a, b, equal_var=False)
    assert res["statistic"] == pytest.approx(t_sp)
    assert res["p_value"] == pytest.approx(p_sp)
    assert res["abs_ci_low"] < res["abs_diff"] < res["abs_ci_high"]


# ---------- Bootstrap ----------

def test_bootstrap_of_constant_groups_is_exact():
    rng = np.random.default_rng(1)
    boot_a = bootstrap_means(np.full(50, 2.0), 200, rng)
    boot_b = bootstrap_means(np.full(50, 1.0), 200, rng)
    ci = bootstrap_diff_ci(boot_a, boot_b)
    assert ci["boot_ci_low"] == pytest.approx(1.0)
    assert ci["boot_ci_high"] == pytest.approx(1.0)


def test_bootstrap_is_reproducible_with_same_seed():
    values = np.arange(100, dtype=float)
    first = bootstrap_means(values, 300, np.random.default_rng(42))
    second = bootstrap_means(values, 300, np.random.default_rng(42))
    assert np.array_equal(first, second)


def test_bootstrap_chunking_handles_uneven_last_chunk():
    means = bootstrap_means(np.arange(10, dtype=float), 1234, np.random.default_rng(3), chunk_size=500)
    assert len(means) == 1234
    assert not np.isnan(means).any()


# ---------- Holm ----------

def test_holm_by_hand():
    # sorted: 0.01*3 = 0.03, 0.03*2 = 0.06, 0.04*1 = 0.04 -> raised to 0.06
    adjusted = holm_adjust([0.01, 0.04, 0.03])
    assert adjusted == pytest.approx([0.03, 0.06, 0.06])


# ---------- Economics ----------

def test_email_economics_simple_numbers():
    # 50 cents extra revenue per customer, 10 cent emails, 40% margin
    e = email_economics(0.50, 0.10, 0.40)
    assert e["incremental_revenue_per_1000"] == pytest.approx(500)
    assert e["incremental_gross_profit_per_1000"] == pytest.approx(200)
    assert e["email_cost_per_1000"] == pytest.approx(100)
    assert e["net_profit_per_1000"] == pytest.approx(100)
    assert e["roi"] == pytest.approx(1.0)
    assert e["breakeven_cost_margin_basis"] == pytest.approx(0.20)


# ---------- Benjamini-Hochberg ----------

def test_bh_by_hand():
    # sorted p: 0.01, 0.02, 0.04 with m = 3 -> 0.01*3/1, 0.02*3/2, 0.04*3/3
    # = 0.03, 0.03, 0.04 (each kept no larger than the one after it)
    from stats_utils import bh_adjust
    assert bh_adjust([0.04, 0.01, 0.02]) == pytest.approx([0.04, 0.03, 0.03])


def test_ztest_handles_zero_successes_without_crashing():
    res = two_proportion_ztest(5, 100, 0, 100)
    assert np.isnan(res["rel_lift"])
    assert res["abs_diff"] == pytest.approx(0.05)
