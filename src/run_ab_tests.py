"""Phase 4: statistical tests and email economics.

Run from the project folder (after run_sql_metrics.py and sanity_checks.py):
    python src/run_ab_tests.py

For each comparison (Mens vs Control, Womens vs Control, Mens vs Womens):
  - visit rate and conversion rate: two-proportion z-test
  - spend per customer: Welch t-test + bootstrap confidence interval
Then a Holm correction across all 9 tests, and money per 1,000 emails.

Spend per converter is reported as DESCRIPTIVE ONLY (see SPEND_PER_CONVERTER_NOTE).

Outputs:
    outputs/results.json            single source of truth for later phases
    outputs/test_results.csv
    outputs/economics.csv
    outputs/roi_sensitivity.csv
    outputs/spend_per_converter_descriptive.csv
    outputs/results_summary.md
"""

import json
from datetime import date

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportion_confint

from config import (ALPHA, STRESS_TEST_COST_PER_EMAIL, ASSUMED_GROSS_MARGIN,
                    BOOTSTRAP_SEED, COMPARISONS, CONTROL, COST_SENSITIVITY, GROUPS,
                    N_BOOTSTRAP, OUTPUTS_DIR, TABLE_NAME)
from db import get_engine
from results_store import to_builtin, update_results
from stats_utils import (bootstrap_diff_ci, bootstrap_means, email_economics,
                         holm_adjust, two_proportion_ztest, welch_ttest)

SPEND_PER_CONVERTER_NOTE = (
    "Descriptive only, not a causal comparison. Buyers are not a randomised group: "
    "the email itself changes who converts (it may tip extra, perhaps lower-spending, "
    "customers into buying), so comparing average basket size between groups can be "
    "biased. Use spend per customer for the revenue effect."
)

GROUP_KEYS = {"Mens E-Mail": "mens", "Womens E-Mail": "womens", "No E-Mail": "control"}


def comparison_key(group_a: str, group_b: str) -> str:
    return f"{GROUP_KEYS[group_a]}_vs_{GROUP_KEYS[group_b]}"


# ---------- Load ----------

def load_data(engine) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_sql(
        f"SELECT segment, visit, conversion, spend FROM {TABLE_NAME} ORDER BY customer_id",
        engine)
    raw["spend"] = raw["spend"].astype(float)

    # Headline group metrics come from the Phase 3 SQL view
    metrics = pd.read_sql("SELECT * FROM v_group_metrics", engine)
    num_cols = metrics.columns.drop("experiment_group")
    metrics[num_cols] = metrics[num_cols].astype(float)
    metrics = metrics.set_index("experiment_group").loc[GROUPS]
    return raw, metrics


# ---------- Tests ----------

def proportion_tests(raw, group_a, group_b) -> list[dict]:
    a, b = raw[raw["segment"] == group_a], raw[raw["segment"] == group_b]
    rows = []
    for col, metric in [("visit", "visit_rate"), ("conversion", "conversion_rate")]:
        res = two_proportion_ztest(a[col].sum(), len(a), b[col].sum(), len(b))
        rows.append({"metric": metric, "test": "two-proportion z-test",
                     "value_a": res.pop("rate_a"), "value_b": res.pop("rate_b"), **res})
    return rows


def spend_test(raw, group_a, group_b, boot: dict) -> dict:
    a = raw.loc[raw["segment"] == group_a, "spend"]
    b = raw.loc[raw["segment"] == group_b, "spend"]
    res = welch_ttest(a, b)
    res.update(bootstrap_diff_ci(boot[group_a], boot[group_b]))
    return {"metric": "spend_per_customer", "test": "Welch t-test",
            "value_a": res.pop("mean_a"), "value_b": res.pop("mean_b"),
            # Relative lift CI for spend comes from the bootstrap
            "rel_ci_low": res["boot_rel_ci_low"], "rel_ci_high": res["boot_rel_ci_high"],
            **res}


def run_all_tests(raw: pd.DataFrame) -> pd.DataFrame:
    # Bootstrap each group once; the same resamples serve every comparison
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    boot = {g: bootstrap_means(raw.loc[raw["segment"] == g, "spend"], N_BOOTSTRAP, rng)
            for g in GROUPS}

    rows = []
    for group_a, group_b in COMPARISONS:
        meta = {"comparison": f"{group_a} vs {group_b}",
                "comparison_key": comparison_key(group_a, group_b),
                "group_a": group_a, "group_b": group_b}
        for res in proportion_tests(raw, group_a, group_b) + [spend_test(raw, group_a, group_b, boot)]:
            rows.append({**meta, **res})

    results = pd.DataFrame(rows)
    # Holm across the whole family of 9 tests
    results["p_holm"] = holm_adjust(results["p_value"])
    results["significant_holm"] = results["p_holm"] < ALPHA
    return results


# ---------- Per-group 95% intervals (for charts) ----------

def group_intervals(raw: pd.DataFrame) -> dict:
    """95% interval for each group's own rate / mean, so charts can show
    error bars instead of numbers that look exact.
    Rates: Wilson interval (behaves well for small rates like 0.57%).
    Spend per customer: mean +/- t * standard error."""
    out = {}
    for g in GROUPS:
        sub = raw[raw["segment"] == g]
        n = len(sub)
        row = {}
        for col, metric in [("visit", "visit_rate"), ("conversion", "conversion_rate")]:
            low, high = proportion_confint(sub[col].sum(), n, alpha=0.05, method="wilson")
            row[metric] = {"value": sub[col].mean(), "ci_low": low, "ci_high": high}
        se = sub["spend"].std(ddof=1) / np.sqrt(n)
        t_crit = stats.t.ppf(0.975, n - 1)
        mean = sub["spend"].mean()
        row["spend_per_customer"] = {"value": mean, "ci_low": mean - t_crit * se,
                                     "ci_high": mean + t_crit * se}
        out[g] = row
    return out


# ---------- Spend per converter (descriptive) ----------

def spend_per_converter_table(metrics: pd.DataFrame) -> pd.DataFrame:
    table = metrics[["conversions", "total_revenue", "spend_per_converter"]].reset_index()
    table["conversions"] = table["conversions"].astype(int)
    table["note"] = "descriptive only"
    return table


# ---------- Economics ----------

def economics_table(results: pd.DataFrame) -> pd.DataFrame:
    """Money per 1,000 emails for each email vs sending nothing."""
    spend = results[(results["metric"] == "spend_per_customer") & (results["group_b"] == CONTROL)]
    rows = []
    for r in spend.itertuples():
        point = email_economics(r.abs_diff, STRESS_TEST_COST_PER_EMAIL, ASSUMED_GROSS_MARGIN)
        rows.append({
            "comparison": r.comparison, "comparison_key": r.comparison_key,
            "lift_per_customer": r.abs_diff,
            **point,
            # Uncertainty: same calculation at the ends of the bootstrap CI
            "incremental_revenue_per_1000_ci_low": r.boot_ci_low * 1000,
            "incremental_revenue_per_1000_ci_high": r.boot_ci_high * 1000,
            "net_profit_per_1000_ci_low": email_economics(
                r.boot_ci_low, STRESS_TEST_COST_PER_EMAIL, ASSUMED_GROSS_MARGIN)["net_profit_per_1000"],
            "net_profit_per_1000_ci_high": email_economics(
                r.boot_ci_high, STRESS_TEST_COST_PER_EMAIL, ASSUMED_GROSS_MARGIN)["net_profit_per_1000"],
        })
    return pd.DataFrame(rows)


def roi_sensitivity(economics: pd.DataFrame) -> pd.DataFrame:
    """ROI for a range of assumed email costs (gross margin held fixed)."""
    rows = []
    for r in economics.itertuples():
        for cost in COST_SENSITIVITY:
            e = email_economics(r.lift_per_customer, cost, ASSUMED_GROSS_MARGIN)
            rows.append({"comparison": r.comparison, "comparison_key": r.comparison_key,
                         "assumed_cost_per_email": cost,
                         "assumed_gross_margin": ASSUMED_GROSS_MARGIN,
                         "net_profit_per_1000": e["net_profit_per_1000"], "roi": e["roi"]})
    return pd.DataFrame(rows)


# ---------- results.json ----------

def build_results(metrics, results, spc, economics, sensitivity) -> dict:
    sanity = json.loads((OUTPUTS_DIR / "sanity_checks.json").read_text(encoding="utf-8"))
    return to_builtin({
        "meta": {
            "dataset": "Hillstrom MineThatData E-Mail Analytics Challenge (2008)",
            "generated_by": "src/run_ab_tests.py",
            "generated_on": date.today().isoformat(),
            "n_customers": int(metrics["customers"].sum()),
            "groups": GROUPS,
            "alpha": ALPHA,
            "multiple_testing": f"Holm correction across {len(results)} tests",
            "n_bootstrap": N_BOOTSTRAP,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "assumptions": {
            "gross_margin": {"value": ASSUMED_GROSS_MARGIN, "unit": "share of revenue",
                             "source": "ASSUMED, not in the data; set in src/config.py"},
            "stress_test_cost_per_email": {
                "value": STRESS_TEST_COST_PER_EMAIL, "unit": "USD per email",
                "source": "ASSUMED, not in the data; set in src/config.py",
                "note": "Deliberately pessimistic stress test; typical bulk email costs are "
                        "far lower. Lead with break-even cost and the sensitivity range."},
            "cost_sensitivity_range": {"values": COST_SENSITIVITY, "unit": "USD per email",
                                       "source": "ASSUMED range for the ROI sensitivity table"},
        },
        "sanity_checks": {
            "srm_p_value": sanity["srm"]["p_value"],
            "srm_detected": sanity["srm"]["srm_detected"],
            "max_abs_smd": sanity["balance"]["max_abs_smd"],
            "n_smd_above_threshold": sanity["balance"]["n_smd_above_threshold"],
            "smd_threshold": sanity["balance"]["smd_threshold"],
        },
        "group_metrics": {g: metrics.loc[g].to_dict() for g in GROUPS},
        "tests": results.to_dict(orient="records"),
        "spend_per_converter": {
            "note": SPEND_PER_CONVERTER_NOTE,
            "by_group": spc.set_index("experiment_group")["spend_per_converter"].to_dict(),
        },
        "economics_note": (
            "Lead with breakeven_cost_margin_basis (depends only on the assumed margin) and "
            "roi_sensitivity. Fields gross profit / email cost / net profit / roi in 'economics' "
            "use the pessimistic stress-test cost per email."),
        "economics": {r["comparison_key"]: r for r in economics.to_dict(orient="records")},
        "roi_sensitivity": sensitivity.to_dict(orient="records"),
    })


# ---------- Readable summary ----------

def money(x: float, decimals: int = 2) -> str:
    """$1,234.50 or -$30.12 (sign before the dollar sign)."""
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.{decimals}f}"


def fmt_metric(metric: str, x: float) -> str:
    return money(x, 4) if metric == "spend_per_customer" else f"{x:.2%}"


def summary_markdown(results, economics, spc, sensitivity) -> str:
    lines = ["# Phase 4: test results", "",
             "_Generated by src/run_ab_tests.py. Full detail in outputs/results.json._", "",
             f"Significance judged on Holm-adjusted p-values at {ALPHA} across {len(results)} tests. "
             "A p-value is the probability of seeing a difference at least this large if the "
             "email truly had no effect; the confidence interval shows how big the effect is.", "",
             "| comparison | metric | A | B | difference (95% CI) | relative lift (95% CI) | p | p (Holm) | significant |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in results.itertuples():
        f = lambda x: fmt_metric(r.metric, x)
        lines.append(
            f"| {r.comparison} | {r.metric} | {f(r.value_a)} | {f(r.value_b)} | "
            f"{f(r.abs_diff)} ({f(r.abs_ci_low)} to {f(r.abs_ci_high)}) | "
            f"{r.rel_lift:.1%} ({r.rel_ci_low:.1%} to {r.rel_ci_high:.1%}) | "
            f"{r.p_value:.2e} | {r.p_holm:.2e} | {'yes' if r.significant_holm else 'no'} |")

    lines += ["", "Spend per customer, bootstrap 95% CI for the difference:", ""]
    for r in results[results["metric"] == "spend_per_customer"].itertuples():
        lines.append(f"- {r.comparison}: {money(r.boot_ci_low, 4)} to {money(r.boot_ci_high, 4)} "
                     f"(Welch: {money(r.abs_ci_low, 4)} to {money(r.abs_ci_high, 4)})")

    lines += ["", "## Spend per converter (descriptive only)", "", SPEND_PER_CONVERTER_NOTE, "",
              "| group | conversions | spend per converter |", "|---|---|---|"]
    lines += [f"| {r.experiment_group} | {r.conversions} | {money(r.spend_per_converter)} |"
              for r in spc.itertuples()]

    lines += economics_markdown(economics, sensitivity)
    return "\n".join(lines) + "\n"


def economics_markdown(economics, sensitivity) -> list[str]:
    """Lead with break-even (margin assumption only), then the sensitivity
    range, and only then the pessimistic single-cost stress test."""
    lines = ["", "## Is it worth sending? (vs no email)", "",
             f"Cost and margin are not in the data. Gross margin is **assumed** at "
             f"{ASSUMED_GROSS_MARGIN:.0%}.", "",
             "### Break-even cost per email", "",
             "The most one email can cost before sending stops paying for itself.", ""]
    for r in economics.itertuples():
        lines.append(
            f"- {r.comparison}: at an assumed {ASSUMED_GROSS_MARGIN:.0%} margin, it pays for itself "
            f"at any email cost below **{money(r.breakeven_cost_margin_basis, 4)}** "
            f"(revenue basis, ignoring margin: {money(r.breakeven_cost_revenue_basis, 4)}). "
            f"Incremental revenue per 1,000 emails: {money(r.incremental_revenue_per_1000)} "
            f"(95% CI {money(r.incremental_revenue_per_1000_ci_low)} to "
            f"{money(r.incremental_revenue_per_1000_ci_high)}).")

    costs = sorted(sensitivity["assumed_cost_per_email"].unique())
    lines += ["", "### ROI across assumed email costs", "",
              "| comparison | " + " | ".join(money(c) for c in costs) + " |",
              "|---|" + "---|" * len(costs)]
    for comp, grp in sensitivity.groupby("comparison", sort=False):
        grp = grp.set_index("assumed_cost_per_email").loc[costs]
        cells = [f"{r.roi:.0%} ({money(r.net_profit_per_1000)} per 1,000)" for r in grp.itertuples()]
        lines.append(f"| {comp} | " + " | ".join(cells) + " |")

    lines += ["", f"### Pessimistic stress test: {money(STRESS_TEST_COST_PER_EMAIL)} per email", "",
              "This cost is deliberately high (typical bulk email costs are far lower), "
              "so treat it as a worst case, not the expected outcome.", "",
              "| comparison | gross profit per 1,000 | email cost per 1,000 | net profit per 1,000 (95% CI) | ROI |",
              "|---|---|---|---|---|"]
    for r in economics.itertuples():
        lines.append(
            f"| {r.comparison} | {money(r.incremental_gross_profit_per_1000)} | "
            f"{money(r.email_cost_per_1000)} | {money(r.net_profit_per_1000)} "
            f"({money(r.net_profit_per_1000_ci_low)} to {money(r.net_profit_per_1000_ci_high)}) | "
            f"{r.roi:.0%} |")
    return lines


def main() -> None:
    engine = get_engine()
    raw, metrics = load_data(engine)
    print(f"Running tests ({N_BOOTSTRAP:,} bootstrap resamples per group)...")

    results = run_all_tests(raw)
    spc = spend_per_converter_table(metrics)
    economics = economics_table(results)
    sensitivity = roi_sensitivity(economics)

    OUTPUTS_DIR.mkdir(exist_ok=True)
    results.to_csv(OUTPUTS_DIR / "test_results.csv", index=False)
    economics.to_csv(OUTPUTS_DIR / "economics.csv", index=False)
    sensitivity.to_csv(OUTPUTS_DIR / "roi_sensitivity.csv", index=False)
    spc.to_csv(OUTPUTS_DIR / "spend_per_converter_descriptive.csv", index=False)

    update_results({**build_results(metrics, results, spc, economics, sensitivity),
                    "group_intervals": group_intervals(raw)})

    report = summary_markdown(results, economics, spc, sensitivity)
    (OUTPUTS_DIR / "results_summary.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
