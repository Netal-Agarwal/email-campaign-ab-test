"""Phase 6, step 2: sample size and duration for an Olist second-purchase test.

Run from the project folder (after src/olist_baseline.py):
    python src/run_experiment_design.py

Baselines and monthly inflow are read from outputs/olist_baseline.json,
never typed in. Power settings and splits live in src/config.py.

Outputs:
    outputs/olist_sample_size.csv
    outputs/olist_mde_fixed_enrolment.csv
    outputs/experiment_design.md
    results.json section "experiment_design"
"""

import json

import pandas as pd

from config import (ALPHA, DAYS_PER_MONTH, DESIGN_MDES_PP, DESIGN_POWER, DESIGN_SPLITS,
                    FIXED_ENROLMENT_MONTHS, FOLLOW_UP_DAYS, OUTPUTS_DIR,
                    OLIST_ASSUMED_MARGIN, RECOMMENDED_MDE_PP, RECOMMENDED_SPLIT)
from power_utils import enrolment_months, minimum_detectable_effect, required_sample_size
from results_store import update_results

MAIN_BASELINE = "Eligible group (main)"
MAIN_INFLOW = "Main: last 6 months average"

MEMO_UPLIFT_NOTE = (
    "The Olist memo's assumed 1%, 2% and 5% uplifts are absolute percentage points "
    "(1% of the 14,533-customer segment = 145.3 extra repeat customers, as in the memo). "
    "This design uses the same convention: +1 point means, e.g., 1.40% -> 2.40%."
)

LIMITATIONS = [
    "The R$109.90 high-value threshold comes from the Olist RFM scoring on the full "
    "historical data (Jan 2017 to Aug 2018), so it uses information a live campaign "
    "would not have had at the start. In practice, fix the threshold from past data "
    "before the test begins.",
    "July 2018 inflow may be slightly off: those customers reach day 30 in August 2018, "
    "and the last weeks of the Olist extract are incomplete.",
    "Baseline and inflow come from 2017-2018 data. Repeat behaviour and order volumes "
    "may have changed since.",
    "Inflow assumes future months look like the recent past; Olist was still growing "
    "in 2017, so the 19-month average is shown as a slower scenario.",
    "Sample sizes use Cohen's h with a normal approximation, which is standard but "
    "approximate for rates this close to zero.",
    "One primary metric (180-day repeat rate). Checking several metrics, or peeking "
    "at results before the planned end, would need a stricter significance level.",
]


def load_inputs() -> tuple[dict, dict, dict]:
    src = json.loads((OUTPUTS_DIR / "olist_baseline.json").read_text(encoding="utf-8"))
    baselines = {
        MAIN_BASELINE: src["baseline"]["eligible_repeat_rate_180d"],
        "High-value first day, before day-30 filter (comparison)":
            src["baseline"]["high_value_repeat_rate_180d_no_day30_filter"],
        "All customers, Olist README (comparison)": src["checks"]["all_customers_180d_repeat_rate"],
    }
    inflows = {
        MAIN_INFLOW: src["inflow"]["mean_per_month_recent"],
        "Slower: 19-month average": src["inflow"]["mean_per_month_all"],
    }
    return baselines, inflows, src


def sample_size_table(baselines: dict, inflows: dict) -> pd.DataFrame:
    follow_up_months = FOLLOW_UP_DAYS / DAYS_PER_MONTH
    rows = []
    for b_label, base in baselines.items():
        for mde in DESIGN_MDES_PP:
            for split_label, share in DESIGN_SPLITS.items():
                n = required_sample_size(base, mde, ALPHA, DESIGN_POWER, share)
                for i_label, inflow in inflows.items():
                    enrol = enrolment_months(n["n_total"], inflow)
                    rows.append({
                        "baseline_label": b_label, "baseline": base,
                        "mde_pp": mde * 100, "target_rate": n["target_rate"],
                        "split": split_label, "campaign_share": share,
                        "n_campaign": n["n_treatment"], "n_holdout": n["n_control"],
                        "n_total": n["n_total"],
                        "inflow_scenario": i_label, "monthly_inflow": inflow,
                        "enrolment_months": enrol,
                        "follow_up_months": follow_up_months,
                        "total_duration_months": enrol + follow_up_months,
                    })
    return pd.DataFrame(rows)


def fixed_enrolment_table(baselines: dict, inflows: dict) -> pd.DataFrame:
    rows = []
    for b_label, base in baselines.items():
        for months in FIXED_ENROLMENT_MONTHS:
            for i_label, inflow in inflows.items():
                n_total = months * inflow
                for split_label, share in DESIGN_SPLITS.items():
                    m = minimum_detectable_effect(base, n_total, ALPHA, DESIGN_POWER, share)
                    rows.append({
                        "baseline_label": b_label, "baseline": base,
                        "enrolment_months": months, "inflow_scenario": i_label,
                        "monthly_inflow": inflow, "n_total": n_total,
                        "split": split_label, "mde_pp": m["mde_abs"] * 100,
                        "target_rate": m["target_rate"],
                        "total_duration_months": months + FOLLOW_UP_DAYS / DAYS_PER_MONTH,
                    })
    return pd.DataFrame(rows)


# ---------- Report ----------

def pct(x, d=2):
    return f"{x:.{d}%}"


def recommended_design(sizes: pd.DataFrame, inflows: dict, src: dict) -> dict:
    """Pull the recommended row (main baseline) and the simple value check."""
    pick = sizes[(sizes["baseline_label"] == MAIN_BASELINE) & (sizes["split"] == RECOMMENDED_SPLIT)
                 & (sizes["mde_pp"].round(6) == round(RECOMMENDED_MDE_PP * 100, 6))]
    main = pick[pick["inflow_scenario"] == MAIN_INFLOW].iloc[0]
    slower = pick[pick["inflow_scenario"] != MAIN_INFLOW].iloc[0]
    same_mde = sizes[(sizes["baseline_label"] == MAIN_BASELINE) & (sizes["inflow_scenario"] == MAIN_INFLOW)
                     & (sizes["mde_pp"].round(6) == round(RECOMMENDED_MDE_PP * 100, 6))].set_index("split")

    # Value check: if the campaign were rolled out to every eligible customer
    median_value = src["median_repeat_order_value"]["value_brl"]
    extra_repeaters_per_month = inflows[MAIN_INFLOW] * RECOMMENDED_MDE_PP
    return {
        "split": RECOMMENDED_SPLIT, "mde_pp": RECOMMENDED_MDE_PP * 100,
        "baseline": main.baseline, "target_rate": main.target_rate,
        "n_campaign": int(main.n_campaign), "n_holdout": int(main.n_holdout), "n_total": int(main.n_total),
        "main": {"inflow": main.monthly_inflow, "enrolment_months": main.enrolment_months,
                 "total_duration_months": main.total_duration_months},
        "slower": {"inflow": slower.monthly_inflow, "enrolment_months": slower.enrolment_months,
                   "total_duration_months": slower.total_duration_months},
        "compare_splits_enrolment_months": same_mde["enrolment_months"].to_dict(),
        "compare_splits_total_months": same_mde["total_duration_months"].to_dict(),
        "value_check": {
            "extra_repeat_orders_per_month": extra_repeaters_per_month,
            "median_repeat_order_value_brl": median_value,
            "approx_extra_monthly_revenue_brl": extra_repeaters_per_month * median_value,
            # Revenue the +1 pt lift brings per contacted customer: an UPPER
            # limit on offer cost, because it ignores margin / commission
            "max_offer_cost_per_customer_revenue_basis_brl": RECOMMENDED_MDE_PP * median_value,
            "assumed_margin": OLIST_ASSUMED_MARGIN,
            "max_offer_cost_per_customer_at_assumed_margin_brl":
                RECOMMENDED_MDE_PP * median_value * OLIST_ASSUMED_MARGIN,
            "note": src["median_repeat_order_value"]["note"],
        },
    }


def recommended_markdown(rec: dict) -> list[str]:
    v = rec["value_check"]
    comp = rec["compare_splits_enrolment_months"]
    tot = rec["compare_splits_total_months"]
    return [
        "## Recommended design", "",
        f"**{rec['split']} campaign/hold-out split, designed to detect +{rec['mde_pp']:g} percentage "
        f"point ({pct(rec['baseline'])} to {pct(rec['target_rate'])}).**", "",
        f"- Customers needed: {rec['n_total']:,} in total ({rec['n_campaign']:,} campaign, "
        f"{rec['n_holdout']:,} hold-out).",
        f"- Main inflow ({rec['main']['inflow']:,.0f} a month): {rec['main']['enrolment_months']:.1f} "
        f"months of enrolment, {rec['main']['total_duration_months']:.1f} months in total.",
        f"- Slower inflow ({rec['slower']['inflow']:,.0f} a month): {rec['slower']['enrolment_months']:.1f} "
        f"months of enrolment, {rec['slower']['total_duration_months']:.1f} months in total.", "",
        "Why this design:", "",
        f"- +{rec['mde_pp']:g} point is the smallest uplift the Olist memo assumed, so the test can "
        "confirm or rule out the memo's lowest scenario.",
        f"- {rec['split']} gives the offer to most eligible customers, which marketing teams usually "
        f"want, at a modest cost in time: {comp['80/20']:.1f} months of enrolment against "
        f"{comp['50/50']:.1f} for 50/50 and {comp['90/10']:.1f} for 90/10 (main inflow).",
        f"- The {FOLLOW_UP_DAYS}-day follow-up is fixed, so in total time 80/20 takes "
        f"{tot['80/20']:.1f} months against {tot['50/50']:.1f} for 50/50, while 90/10 stretches it "
        f"to {tot['90/10']:.1f}. Below a 20% hold-out the extra wait grows quickly.", "",
        "**Is +1 point worth it?** (approximate)", "",
        f"- If the offer went to every eligible customer, +{rec['mde_pp']:g} point at the main inflow "
        f"means about {v['extra_repeat_orders_per_month']:.1f} extra repeat orders a month. At the "
        f"Olist memo's median repeat-order value of R${v['median_repeat_order_value_brl']:,.2f}, that is "
        f"roughly R${v['approx_extra_monthly_revenue_brl']:,.0f} of extra product revenue a month, "
        "before offer costs.",
        f"- Revenue-based upper limit on the offer's cost: about "
        f"R${v['max_offer_cost_per_customer_revenue_basis_brl']:,.2f} per contacted customer, the revenue "
        f"a +{rec['mde_pp']:g} point lift brings in per customer. The affordable cost is lower once "
        f"margin or commission is taken out: at an assumed {v['assumed_margin']:.0%} margin (not in "
        f"the data), about R${v['max_offer_cost_per_customer_at_assumed_margin_brl']:,.2f} per customer.",
        "- Approximate: it uses the median (not the mean) second-visit value of all 180-day "
        "repeaters, not just high-value customers, and product revenue only.", "",
        "The full tables follow.", ""]


def summary_markdown(baselines, inflows, src, sizes, fixed, rec) -> str:
    base = baselines[MAIN_BASELINE]
    inflow_main = inflows[MAIN_INFLOW]
    b = src["baseline"]
    L = ["# Phase 6: designing an A/B test for the Olist second-purchase campaign", "",
         "_Generated by src/run_experiment_design.py from outputs/olist_baseline.json._", ""]
    L += recommended_markdown(rec)
    L += ["## The test", "",
         "- **Who:** first-time Olist customers whose first-day product value is at least "
         f"R${src['checks']['high_value_threshold']:,.2f} (the Olist 'high-value' boundary) and who "
         f"have not bought again by day {src['definitions']['contact_day']}. These customers can "
         "be identified at contact time, unlike the hindsight-defined 'Promising high-value "
         "one-timers' segment.",
         "- **What:** a second-purchase offer tied to the category they first bought, sent on "
         f"day {src['definitions']['contact_day']}; a random hold-out gets nothing.",
         f"- **Primary metric:** repeat purchase within "
         f"{src['definitions']['repeat_window_days_from_first_order']} days of the FIRST order "
         f"(the Olist definition), i.e. between day {src['definitions']['contact_day'] + 1} and day "
         f"{src['definitions']['repeat_window_days_from_first_order']}.",
         "- **Enrolment:** continuous. Every newly eligible customer is randomised on their day "
         f"{src['definitions']['contact_day']}. Each needs {FOLLOW_UP_DAYS} days of follow-up after "
         "contact, so total duration = enrolment months + "
         f"{FOLLOW_UP_DAYS / DAYS_PER_MONTH:.1f} months.",
         f"- **Settings:** two-sided test, significance level {ALPHA}, power {DESIGN_POWER:.0%}.", "",
         "## Inputs (computed read-only from the Olist database)", "",
         "| baseline | 180-day repeat rate | customers |", "|---|---|---|",
         f"| {MAIN_BASELINE} | {pct(base)} | {b['eligible_customers']:,} |",
         f"| High-value first day, before day-30 filter (comparison) | "
         f"{pct(b['high_value_repeat_rate_180d_no_day30_filter'])} | {b['high_value_first_day_customers']:,} |",
         f"| All customers, Olist README (comparison) | "
         f"{pct(src['checks']['all_customers_180d_repeat_rate'])} | {src['checks']['all_customers_180d_n']:,} |", "",
         "| inflow scenario | newly eligible customers per month |", "|---|---|"]
    L += [f"| {k} | {v:,.0f} |" for k, v in inflows.items()]
    L += ["", f"**Uplifts:** {MEMO_UPLIFT_NOTE}", ""]

    # Main table: main baseline, all MDEs and splits, both inflows
    main = sizes[sizes["baseline_label"] == MAIN_BASELINE]
    L += ["## Sample size and duration (main baseline)", "",
          f"Baseline {pct(base)}. Enrolment months at {inflow_main:,.0f} per month (main) and "
          f"{inflows['Slower: 19-month average']:,.0f} per month (slower).", "",
          "| uplift | target rate | split (campaign/hold-out) | campaign | hold-out | total | enrolment months (main) | total duration (main) | enrolment months (slower) | total duration (slower) |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for (mde, split), g in main.groupby(["mde_pp", "split"], sort=False):
        m = g[g["inflow_scenario"] == MAIN_INFLOW].iloc[0]
        s = g[g["inflow_scenario"] != MAIN_INFLOW].iloc[0]
        L.append(f"| +{mde:g} pt | {pct(m.target_rate)} | {split} | {m.n_campaign:,} | {m.n_holdout:,} | "
                 f"{m.n_total:,} | {m.enrolment_months:.1f} | {m.total_duration_months:.1f} | "
                 f"{s.enrolment_months:.1f} | {s.total_duration_months:.1f} |")

    # Sensitivity to baseline, 50/50, main inflow
    sens = sizes[(sizes["split"] == "50/50") & (sizes["inflow_scenario"] == MAIN_INFLOW)]
    L += ["", "## Sensitivity: what if the baseline were different? (50/50, main inflow)", "",
          "| uplift | " + " | ".join(f"{k} ({pct(v)})" for k, v in baselines.items()) + " |",
          "|---|" + "---|" * len(baselines)]
    for mde, g in sens.groupby("mde_pp", sort=False):
        cells = [f"{g[g['baseline_label'] == k].iloc[0].n_total:,} customers, "
                 f"{g[g['baseline_label'] == k].iloc[0].enrolment_months:.1f} months"
                 for k in baselines]
        L.append(f"| +{mde:g} pt | " + " | ".join(cells) + " |")

    # Fixed enrolment MDE
    fm = fixed[fixed["baseline_label"] == MAIN_BASELINE]
    L += ["", "## Smallest detectable uplift with a fixed enrolment period (main baseline)", "",
          "| enrolment | inflow | customers enrolled | split | smallest detectable uplift | target rate | total duration |",
          "|---|---|---|---|---|---|---|"]
    for r in fm.itertuples():
        L.append(f"| {r.enrolment_months} months | {r.inflow_scenario} | {r.n_total:,.0f} | {r.split} | "
                 f"+{r.mde_pp:.2f} pt | {pct(r.target_rate)} | {r.total_duration_months:.1f} months |")

    L += ["", "## Why the split matters", "",
          "A 50/50 split needs the fewest customers in total. Shrinking the hold-out (80/20, "
          "90/10) means more customers get the offer, but the small hold-out becomes the noisy "
          "part of the comparison, so the total sample, and the enrolment time, grow.", "",
          "## Limitations", ""]
    L += [f"- {x}" for x in LIMITATIONS]
    return "\n".join(L) + "\n"


def main() -> None:
    baselines, inflows, src = load_inputs()
    sizes = sample_size_table(baselines, inflows)
    fixed = fixed_enrolment_table(baselines, inflows)
    rec = recommended_design(sizes, inflows, src)

    sizes.to_csv(OUTPUTS_DIR / "olist_sample_size.csv", index=False)
    fixed.to_csv(OUTPUTS_DIR / "olist_mde_fixed_enrolment.csv", index=False)

    update_results({"experiment_design": {
        "source": "outputs/olist_baseline.json (read-only queries on the Olist database)",
        "eligibility": {
            "high_value_threshold_brl": src["checks"]["high_value_threshold"],
            "contact_day": src["definitions"]["contact_day"],
            "repeat_window_days_from_first_order": src["definitions"]["repeat_window_days_from_first_order"],
            "cohort": src["definitions"]["cohort"],
        },
        "baselines": baselines, "main_baseline": MAIN_BASELINE,
        "monthly_inflow": inflows, "main_inflow": MAIN_INFLOW,
        "settings": {"alpha": ALPHA, "power": DESIGN_POWER, "alternative": "two-sided",
                     "mdes_pp": [m * 100 for m in DESIGN_MDES_PP], "splits": DESIGN_SPLITS,
                     "follow_up_days_after_contact": FOLLOW_UP_DAYS},
        "olist_checks_reproduced": src["checks"],
        "memo_uplift_note": MEMO_UPLIFT_NOTE,
        "sample_sizes": sizes.to_dict(orient="records"),
        "mde_fixed_enrolment": fixed.to_dict(orient="records"),
        "recommended_design": rec,
        "limitations": LIMITATIONS,
    }})

    report = summary_markdown(baselines, inflows, src, sizes, fixed, rec)
    (OUTPUTS_DIR / "experiment_design.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
