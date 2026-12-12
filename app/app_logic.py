"""Small calculations the app redoes live when a slider moves.

Kept apart from the Streamlit page so they can be unit-tested against the
saved outputs (the app must give the same answers as the analysis scripts).
"""

import sys
from pathlib import Path

# Reuse the project's own src/power_utils.py (pure maths, no database or API
# code). The path is worked out from this file, so it works from any folder,
# including the repo root, which is where Streamlit Cloud runs the app.
SRC = str(Path(__file__).resolve().parent.parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from power_utils import enrolment_months, required_sample_size  # noqa: E402


def live_economics(lift_per_customer: float, revenue_ci_per_1000: tuple, margin: float,
                   cost_per_email: float) -> dict:
    """Break-even and return for one email at an ASSUMED margin and cost.

    lift_per_customer: extra revenue per emailed customer (from the test)
    revenue_ci_per_1000: 95% interval of extra revenue per 1,000 emails
    """
    profit_per_email = lift_per_customer * margin          # extra gross profit per email
    net_per_1000 = 1000 * (profit_per_email - cost_per_email)
    low, high = revenue_ci_per_1000
    return {
        "breakeven_cost": profit_per_email,                  # sending pays below this cost
        "net_per_1000": net_per_1000,
        "net_per_1000_ci": (low * margin - 1000 * cost_per_email,
                            high * margin - 1000 * cost_per_email),
        "roi": (profit_per_email - cost_per_email) / cost_per_email if cost_per_email > 0 else None,
    }


def sending_verdict(net_per_1000: float, ci: tuple) -> str:
    """Plain wording that never sounds surer than the 95% interval allows."""
    low, high = ci
    if low > 0:
        return "sending pays"
    if high < 0:
        return "sending loses money"
    if net_per_1000 > 0:
        return "sending probably pays, but the 95% interval includes a loss at this cost"
    if net_per_1000 < 0:
        return "sending probably loses money, but the 95% interval includes a profit at this cost"
    return "sending breaks even, but the 95% interval includes both a loss and a profit at this cost"


def design_for(baseline: float, mde_pp: float, campaign_share: float, alpha: float,
               power: float, monthly_inflow: float, follow_up_months: float) -> dict:
    """Sample size and duration for one design, using the project's own power helper."""
    size = required_sample_size(baseline, mde_pp / 100, alpha=alpha, power=power,
                                treatment_share=campaign_share)
    enrol = enrolment_months(size["n_total"], monthly_inflow)
    return {**size, "enrolment_months": enrol, "total_duration_months": enrol + follow_up_months}
