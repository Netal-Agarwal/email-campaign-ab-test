"""Pure functions for building and scoring a segment targeting policy.

Arms (experiment groups) are coded as numbers so we can use fast
np.bincount sums: 0 = Mens E-Mail, 1 = Womens E-Mail, 2 = No E-Mail.
A policy is just an array: for each segment level, which arm to "use".
Choosing arm 2 means "don't email this segment".
"""

import numpy as np

MENS_ARM, WOMENS_ARM, CONTROL_ARM = 0, 1, 2
N_ARMS = 3
ARM_LABELS = {MENS_ARM: "Mens E-Mail", WOMENS_ARM: "Womens E-Mail", CONTROL_ARM: "No email"}


def cell_stats(seg_codes, arm_codes, spend, conversion, n_segs: int) -> dict:
    """Sums and counts for every (segment level, arm) cell."""
    cell = seg_codes * N_ARMS + arm_codes  # one id per cell
    size = n_segs * N_ARMS
    shape = (n_segs, N_ARMS)
    counts = np.bincount(cell, minlength=size).reshape(shape)
    spend_sum = np.bincount(cell, weights=spend, minlength=size).reshape(shape)
    conv_sum = np.bincount(cell, weights=conversion, minlength=size).reshape(shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_spend = spend_sum / counts
    return {"counts": counts, "mean_spend": mean_spend, "conversions": conv_sum}


def best_action(mean_spend_row) -> int:
    """Pick the email with the larger lift in spend per customer vs no email;
    if neither email beats no email, don't send."""
    lifts = mean_spend_row[[MENS_ARM, WOMENS_ARM]] - mean_spend_row[CONTROL_ARM]
    best = int(np.argmax(lifts))
    return best if lifts[best] > 0 else CONTROL_ARM


def choose_actions(stats: dict, min_conversions: int, guarded: bool,
                   fallback_action: int) -> tuple[np.ndarray, np.ndarray]:
    """Decide an action for each segment level from (training) cell stats.

    guarded=True: if any arm in a segment has fewer than min_conversions,
    the segment is too thin to judge on its own, so use fallback_action
    (the best action for the whole training population) instead.
    Returns (actions, small_cell_flags).
    """
    small = stats["conversions"].min(axis=1) < min_conversions
    actions = np.array([best_action(row) for row in stats["mean_spend"]])
    if guarded:
        actions = np.where(small, fallback_action, actions)
    return actions, small


def policy_value(stats: dict, actions: np.ndarray) -> dict:
    """Expected revenue per customer if we followed the policy.

    Because customers were randomised, the customers in segment s who got
    arm a show what spend would look like if everyone in s got arm a.
    We weight each segment by its share of customers.
    """
    seg_share = stats["counts"].sum(axis=1) / stats["counts"].sum()
    rows = np.arange(len(actions))
    value = float(np.sum(seg_share * stats["mean_spend"][rows, actions]))
    no_email = float(np.sum(seg_share * stats["mean_spend"][:, CONTROL_ARM]))
    emailed_share = float(np.sum(seg_share * (actions != CONTROL_ARM)))
    return {
        "revenue_per_customer": value,
        "incremental_revenue_per_1000_customers": (value - no_email) * 1000,
        "emails_per_1000_customers": emailed_share * 1000,
    }
