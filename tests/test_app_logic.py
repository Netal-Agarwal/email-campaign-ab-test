"""The app's live calculations must match the saved analysis outputs."""

import json
from pathlib import Path

import pandas as pd
import pytest

from app_logic import design_for, live_economics, sending_verdict

OUTPUTS = Path(__file__).resolve().parent.parent / "outputs"
RESULTS = json.loads((OUTPUTS / "results.json").read_text(encoding="utf-8"))


def test_calculator_matches_every_row_of_saved_table():
    sizes = pd.read_csv(OUTPUTS / "olist_sample_size.csv")
    settings = RESULTS["experiment_design"]["settings"]
    for row in sizes.itertuples():
        d = design_for(row.baseline, row.mde_pp, row.campaign_share, settings["alpha"],
                       settings["power"], row.monthly_inflow, row.follow_up_months)
        assert (d["n_treatment"], d["n_control"], d["n_total"]) == (row.n_campaign, row.n_holdout, row.n_total)
        assert d["total_duration_months"] == pytest.approx(row.total_duration_months)


def test_live_economics_matches_saved_roi_table():
    margin = RESULTS["assumptions"]["gross_margin"]["value"]
    for row in RESULTS["roi_sensitivity"]:
        e = RESULTS["economics"][row["comparison_key"]]
        v = live_economics(e["lift_per_customer"], (e["incremental_revenue_per_1000_ci_low"],
                                                    e["incremental_revenue_per_1000_ci_high"]),
                           margin, row["assumed_cost_per_email"])
        assert v["net_per_1000"] == pytest.approx(row["net_profit_per_1000"])
        assert v["roi"] == pytest.approx(row["roi"])
        assert v["breakeven_cost"] == pytest.approx(e["breakeven_cost_margin_basis"])


def test_live_economics_interval_matches_saved_stress_test():
    stress = RESULTS["assumptions"]["stress_test_cost_per_email"]["value"]
    margin = RESULTS["assumptions"]["gross_margin"]["value"]
    e = RESULTS["economics"]["mens_vs_control"]
    v = live_economics(e["lift_per_customer"], (e["incremental_revenue_per_1000_ci_low"],
                                                e["incremental_revenue_per_1000_ci_high"]), margin, stress)
    assert v["net_per_1000_ci"] == pytest.approx((e["net_profit_per_1000_ci_low"], e["net_profit_per_1000_ci_high"]))


def test_zero_cost_has_no_roi():
    assert live_economics(1.0, (500, 1500), 0.4, 0.0)["roi"] is None


@pytest.mark.parametrize("net, ci, expected", [
    (200, (90, 320), "sending pays"),
    (70, (-30, 170), "sending probably pays, but the 95% interval includes a loss at this cost"),
    (-70, (-170, 30), "sending probably loses money, but the 95% interval includes a profit at this cost"),
    (-200, (-320, -90), "sending loses money"),
])
def test_sending_verdict_follows_the_interval(net, ci, expected):
    assert sending_verdict(net, ci) == expected


def test_app_runs_without_errors_and_verdict_updates_live():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(OUTPUTS.parent / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "sending pays." in text and "includes a loss at this cost" in text   # Mens, Womens
    cost = next(s for s in at.slider if "cost per email" in s.label)
    cost.set_value(0.5).run()
    assert not at.exception
    assert "sending loses money." in " ".join(m.value for m in at.markdown)
