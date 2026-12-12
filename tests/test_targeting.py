"""Tests for the targeting helpers on tiny hand-made data.

Arms: 0 = Mens, 1 = Womens, 2 = No email.
"""

import numpy as np
import pytest

from targeting import (CONTROL_ARM, MENS_ARM, WOMENS_ARM, best_action,
                       cell_stats, choose_actions, policy_value)


def tiny_stats():
    # Two segments, each with 2 customers per arm (12 customers).
    # Segment 0: Mens customers spend 10 each, Womens 4, control 2
    # Segment 1: Mens 1, Womens 1, control 3  -> no email is best
    seg = np.array([0] * 6 + [1] * 6)
    arm = np.array([0, 0, 1, 1, 2, 2] * 2)
    spend = np.array([10, 10, 4, 4, 2, 2, 1, 1, 1, 1, 3, 3], dtype=float)
    conv = (spend > 0).astype(float)
    return cell_stats(seg, arm, spend, conv, n_segs=2)


def test_cell_stats_means():
    s = tiny_stats()
    assert s["mean_spend"][0].tolist() == [10, 4, 2]
    assert s["counts"].sum() == 12


def test_best_action_picks_biggest_positive_lift_or_no_email():
    s = tiny_stats()
    assert best_action(s["mean_spend"][0]) == MENS_ARM
    assert best_action(s["mean_spend"][1]) == CONTROL_ARM


def test_guarded_policy_falls_back_on_small_cells():
    s = tiny_stats()  # every arm has 2 conversions, far below 30
    naive, small = choose_actions(s, min_conversions=30, guarded=False, fallback_action=WOMENS_ARM)
    guarded, _ = choose_actions(s, min_conversions=30, guarded=True, fallback_action=WOMENS_ARM)
    assert small.all()
    assert naive.tolist() == [MENS_ARM, CONTROL_ARM]
    assert guarded.tolist() == [WOMENS_ARM, WOMENS_ARM]


def test_policy_value_by_hand():
    s = tiny_stats()
    v = policy_value(s, np.array([MENS_ARM, CONTROL_ARM]))
    # equal segment shares: value = 0.5*10 + 0.5*3 = 6.5; no email = 0.5*2 + 0.5*3 = 2.5
    assert v["revenue_per_customer"] == pytest.approx(6.5)
    assert v["incremental_revenue_per_1000_customers"] == pytest.approx(4000)
    assert v["emails_per_1000_customers"] == pytest.approx(500)
