"""Phase 5: who should we email?  (EXPLORATORY)

Run from the project folder (after run_ab_tests.py):
    python src/run_segments.py

Part A - Segment effects (all 64,000 customers)
    For each segment level and each email vs no email: lift in conversion
    rate (z-test) and spend per customer (Welch), with 95% CIs.
    Many subgroups -> many tests, so we report Holm and Benjamini-Hochberg
    adjusted p-values and flag thin cells (< MIN_CONVERSIONS_PER_ARM).

Part B - Targeting policy with an honest check
    Randomly split customers 50/50 (fixed seed). Choose which email (or none)
    each segment gets using the TRAINING half only, then measure the policy
    on the HELD-OUT half and compare with emailing everyone / no one.

Outputs:
    outputs/segment_effects.csv
    outputs/targeting_rules.csv
    outputs/targeting_policies.csv
    outputs/targeting_holdout.csv
    outputs/segments_summary.md
    results.json sections "segments" and "targeting"
"""

import numpy as np
import pandas as pd

from config import (ALPHA, ASSUMED_GROSS_MARGIN, CONTROL, GROUPS, MENS,
                    MIN_CONVERSIONS_PER_ARM, N_BOOTSTRAP_POLICY, OUTPUTS_DIR,
                    POLICY_BOOTSTRAP_SEED, SEGMENT_DIMENSIONS, SPLIT_SEED, WOMENS)
from db import get_engine
from results_store import update_results
from stats_utils import bh_adjust, holm_adjust, two_proportion_ztest, welch_ttest
from targeting import (ARM_LABELS, CONTROL_ARM, MENS_ARM, WOMENS_ARM, best_action,
                       cell_stats, choose_actions, policy_value)

EXPLORATORY_NOTE = (
    "Exploratory: many subgroups were tested, so some apparent differences will be "
    "chance findings. Treat segment results as ideas to confirm in a new test, not as proof."
)
ARM_CODE = {MENS: MENS_ARM, WOMENS: WOMENS_ARM, CONTROL: CONTROL_ARM}


def load_customers() -> pd.DataFrame:
    cols = ", ".join(["customer_id", "segment", "conversion", "spend"]
                     + list(SEGMENT_DIMENSIONS.values()))
    df = pd.read_sql(f"SELECT {cols} FROM v_customers ORDER BY customer_id", get_engine())
    df["spend"] = df["spend"].astype(float)
    return df


# =====================================================================
# Part A: segment effects
# =====================================================================

def effects_for_level(dim, level, sub, treatment) -> list[dict]:
    t = sub[sub["segment"] == treatment]
    c = sub[sub["segment"] == CONTROL]
    conv_t, conv_c = int(t["conversion"].sum()), int(c["conversion"].sum())
    base = {"dimension": dim, "level": level, "treatment": treatment,
            "n_treatment": len(t), "n_control": len(c),
            "conversions_treatment": conv_t, "conversions_control": conv_c,
            "small_cell": min(conv_t, conv_c) < MIN_CONVERSIONS_PER_ARM}

    z = two_proportion_ztest(conv_t, len(t), conv_c, len(c))
    w = welch_ttest(t["spend"], c["spend"])
    return [
        {**base, "metric": "conversion_rate", "value_treatment": z["rate_a"],
         "value_control": z["rate_b"], "abs_diff": z["abs_diff"],
         "abs_ci_low": z["abs_ci_low"], "abs_ci_high": z["abs_ci_high"],
         "rel_lift": z["rel_lift"], "p_value": z["p_value"]},
        {**base, "metric": "spend_per_customer", "value_treatment": w["mean_a"],
         "value_control": w["mean_b"], "abs_diff": w["abs_diff"],
         "abs_ci_low": w["abs_ci_low"], "abs_ci_high": w["abs_ci_high"],
         "rel_lift": w["rel_lift"], "p_value": w["p_value"]},
    ]


def segment_effects(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for dim, col in SEGMENT_DIMENSIONS.items():
        for level, sub in df.groupby(col):
            for treatment in (MENS, WOMENS):
                rows += effects_for_level(dim, level, sub, treatment)
    eff = pd.DataFrame(rows)
    # Adjust across the whole family of segment tests at once
    eff["p_holm"] = holm_adjust(eff["p_value"])
    eff["p_bh"] = bh_adjust(eff["p_value"])
    eff["survives_holm"] = eff["p_holm"] < ALPHA
    eff["survives_bh"] = eff["p_bh"] < ALPHA
    return eff


# =====================================================================
# Part B: targeting policy, chosen on one half, judged on the other
# =====================================================================

def split_halves(n: int) -> np.ndarray:
    """Boolean mask: True = training half. Exactly 50/50, fixed seed."""
    order = np.random.default_rng(SPLIT_SEED).permutation(n)
    is_train = np.zeros(n, dtype=bool)
    is_train[order[: n // 2]] = True
    return is_train


def encode(df: pd.DataFrame, col: str) -> tuple[np.ndarray, list]:
    cat = pd.Categorical(df[col])
    return cat.codes.astype(int), list(cat.categories)


def stats_for(df, seg_codes, n_segs, mask) -> dict:
    return cell_stats(seg_codes[mask], df["arm"].values[mask], df["spend"].values[mask],
                      df["conversion"].values[mask], n_segs)


def overall_best_action(df, is_train) -> int:
    """Best single action for the whole training half (the guarded fallback)."""
    one_segment = np.zeros(len(df), dtype=int)
    return best_action(stats_for(df, one_segment, 1, is_train)["mean_spend"][0])


def fixed_policy(n_segs: int, arm: int) -> np.ndarray:
    return np.full(n_segs, arm)


def evaluate_dimensions(df, is_train, fallback) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    policy_rows, rule_rows, cache = [], [], {}
    for dim, col in SEGMENT_DIMENSIONS.items():
        codes, levels = encode(df, col)
        train = stats_for(df, codes, len(levels), is_train)
        test = stats_for(df, codes, len(levels), ~is_train)
        mens_all = fixed_policy(len(levels), MENS_ARM)

        for policy_type, guarded in (("guarded", True), ("naive", False)):
            actions, small = choose_actions(train, MIN_CONVERSIONS_PER_ARM, guarded, fallback)
            cache[(dim, policy_type)] = (codes, levels, actions)
            ins, out = policy_value(train, actions), policy_value(test, actions)
            ins_mens, out_mens = policy_value(train, mens_all), policy_value(test, mens_all)
            policy_rows.append({
                "dimension": dim, "policy_type": policy_type,
                "n_levels": len(levels), "n_small_cells_train": int(small.sum()),
                "n_levels_using_fallback": int((small & guarded).sum()),
                "same_as_mens_all": bool((actions == MENS_ARM).all()),
                "in_sample_incremental_per_1000": ins["incremental_revenue_per_1000_customers"],
                "held_out_incremental_per_1000": out["incremental_revenue_per_1000_customers"],
                # Mens-for-all scored with THIS dimension's segment weights,
                # so policy minus this column is an exact subtraction
                "in_sample_mens_all_per_1000": ins_mens["incremental_revenue_per_1000_customers"],
                "held_out_mens_all_per_1000": out_mens["incremental_revenue_per_1000_customers"],
                "emails_per_1000": ins["emails_per_1000_customers"],
                "in_sample_vs_mens_all_per_1000":
                    ins["incremental_revenue_per_1000_customers"] - ins_mens["incremental_revenue_per_1000_customers"],
                "held_out_vs_mens_all_per_1000":
                    out["incremental_revenue_per_1000_customers"] - out_mens["incremental_revenue_per_1000_customers"],
            })
            for i, level in enumerate(levels):
                rule_rows.append({
                    "dimension": dim, "level": level, "policy_type": policy_type,
                    "action": ARM_LABELS[int(actions[i])],
                    "train_lift_mens": train["mean_spend"][i, MENS_ARM] - train["mean_spend"][i, CONTROL_ARM],
                    "train_lift_womens": train["mean_spend"][i, WOMENS_ARM] - train["mean_spend"][i, CONTROL_ARM],
                    "train_min_conversions": int(train["conversions"][i].min()),
                    "train_control_conversions": int(train["conversions"][i, CONTROL_ARM]),
                    "small_cell_train": bool(small[i]),
                })
    policies = pd.DataFrame(policy_rows)
    # Pick the dimension using IN-SAMPLE results only (what an analyst would
    # do): the biggest training-half gain over simply emailing everyone the
    # Mens email. Then report how that choice holds up on the held-out half.
    # (Ties, e.g. several policies identical to Mens-for-all, go to the first.)
    policies["selected"] = False
    for ptype, grp in policies.groupby("policy_type"):
        policies.loc[grp["in_sample_vs_mens_all_per_1000"].idxmax(), "selected"] = True
    return policies, pd.DataFrame(rule_rows), cache


def holdout_table(df, is_train, policies, cache) -> pd.DataFrame:
    """Held-out comparison of the selected policies vs simple strategies,
    with bootstrap CIs (resampling held-out customers)."""
    rng = np.random.default_rng(POLICY_BOOTSTRAP_SEED)
    test_idx = np.flatnonzero(~is_train)
    rows = []
    for sel in policies[policies["selected"]].itertuples():
        codes, levels, actions = cache[(sel.dimension, sel.policy_type)]
        n = len(levels)
        strategies = {
            f"{sel.policy_type} targeting by {sel.dimension}": actions,
            "Email everyone (Mens)": fixed_policy(n, MENS_ARM),
            "Email everyone (Womens)": fixed_policy(n, WOMENS_ARM),
            "Email no one": fixed_policy(n, CONTROL_ARM),
        }
        test = stats_for(df, codes, n, ~is_train)
        train = stats_for(df, codes, n, is_train)
        point = {k: policy_value(test, a) for k, a in strategies.items()}
        in_sample = {k: policy_value(train, a) for k, a in strategies.items()}

        boot = {k: np.empty(N_BOOTSTRAP_POLICY) for k in strategies}
        for b in range(N_BOOTSTRAP_POLICY):
            idx = rng.choice(test_idx, size=len(test_idx), replace=True)
            s = cell_stats(codes[idx], df["arm"].values[idx], df["spend"].values[idx],
                           df["conversion"].values[idx], n)
            for k, a in strategies.items():
                boot[k][b] = policy_value(s, a)["incremental_revenue_per_1000_customers"]

        mens_key = "Email everyone (Mens)"
        for k in strategies:
            inc = point[k]["incremental_revenue_per_1000_customers"]
            emails = point[k]["emails_per_1000_customers"]
            diff_vs_mens = boot[k] - boot[mens_key]
            rows.append({
                "selected_policy": f"{sel.policy_type} ({sel.dimension})",
                "policy_type": sel.policy_type, "dimension": sel.dimension,
                "strategy": k,
                "in_sample_incremental_per_1000": in_sample[k]["incremental_revenue_per_1000_customers"],
                "held_out_incremental_per_1000": inc,
                "held_out_ci_low": np.percentile(boot[k], 2.5),
                "held_out_ci_high": np.percentile(boot[k], 97.5),
                "emails_per_1000": emails,
                "held_out_vs_mens_all_per_1000": inc - point[mens_key]["incremental_revenue_per_1000_customers"],
                "vs_mens_all_ci_low": np.percentile(diff_vs_mens, 2.5),
                "vs_mens_all_ci_high": np.percentile(diff_vs_mens, 97.5),
                # Break-even cost per email (assumed margin), held-out
                "breakeven_cost_per_email_margin_basis":
                    (inc / emails) * ASSUMED_GROSS_MARGIN if emails > 0 else np.nan,
            })
    return pd.DataFrame(rows)


# =====================================================================
# Reporting
# =====================================================================

def money(x, d=2):
    if pd.isna(x):
        return "n/a"
    return f"{'-' if x < 0 else ''}${abs(x):,.{d}f}"


def money_diff(a, b):
    """Difference of the two figures AS SHOWN (rounded to cents), so anyone
    subtracting the numbers in the report gets exactly this answer."""
    return money(round(a, 2) - round(b, 2))


def summary_markdown(eff, policies, rules, holdout, fallback, train_info) -> str:
    spend = eff[eff["metric"] == "spend_per_customer"]
    guarded = policies[policies["policy_type"] == "guarded"]
    n_guarded, n_guarded_same = len(guarded), int(guarded["same_as_mens_all"].sum())
    L = ["# Phase 5: who should we email? (exploratory)", "",
         "_Generated by src/run_segments.py._", "", f"**{EXPLORATORY_NOTE}**", "",
         "## A. Segment effects (all customers)", "",
         f"- Tests in the family: {len(eff)} (segment levels x 2 emails x 2 metrics)",
         f"- Survive Holm (p_holm < {ALPHA}): {int(eff['survives_holm'].sum())}",
         f"- Survive Benjamini-Hochberg (p_bh < {ALPHA}): {int(eff['survives_bh'].sum())}",
         f"- Flagged small cell (fewer than {MIN_CONVERSIONS_PER_ARM} conversions in an arm): "
         f"{int(eff['small_cell'].sum())}", "",
         "Spend per customer lift vs no email (95% CI):", "",
         "| dimension | level | email | lift | 95% CI | p (BH) | survives BH | survives Holm | small cell |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in spend.itertuples():
        L.append(f"| {r.dimension} | {r.level} | {r.treatment} | {money(r.abs_diff, 4)} | "
                 f"{money(r.abs_ci_low, 4)} to {money(r.abs_ci_high, 4)} | {r.p_bh:.3g} | "
                 f"{'yes' if r.survives_bh else 'no'} | {'yes' if r.survives_holm else 'no'} | "
                 f"{'yes' if r.small_cell else ''} |")

    # Facts behind the guarded result, all from the training half
    guarded_rules = rules[rules["policy_type"] == "guarded"]
    n_levels = len(guarded_rules)
    n_levels_thin_control = int((guarded_rules["train_control_conversions"] < MIN_CONVERSIONS_PER_ARM).sum())

    L += ["", "Conversion-rate results are in outputs/segment_effects.csv.", "",
          "## B. Targeting policy, chosen on one half, judged on the other", "",
          f"Customers were split 50/50 at random (seed {SPLIT_SEED}). The rule for each segment "
          "(Mens email, Womens email, or no email) was picked on the training half using the "
          "lift in spend per customer. The dimension with the best training-half gain over "
          "Mens-for-all was then scored on the held-out half.", "",
          f"There are {n_guarded} versions of each policy, one per segment dimension "
          f"({', '.join(SEGMENT_DIMENSIONS)}): each version splits customers by that one "
          "dimension only.", "",
          f"- **Guarded** policy: segments with fewer than {MIN_CONVERSIONS_PER_ARM} conversions "
          f"in any arm (training half) fall back to the overall best action on the training "
          f"half ({ARM_LABELS[fallback]}).",
          "- **Naive** policy: uses every segment's own estimate, however thin. Shown only to "
          "illustrate over-fitting.", "",
          "### What the guarded policy tells us", "",
          f"In the training half, the No E-Mail group has only {train_info['control_buyers_train']} "
          f"buyers in total, and {n_levels_thin_control} of {n_levels} segment levels have fewer "
          f"than {MIN_CONVERSIONS_PER_ARM} control buyers. So {n_guarded_same} of {n_guarded} "
          "guarded versions fell back to Mens-for-all in every segment. That is a sample-size "
          "limit, not evidence that the Mens email is best in every segment. The honest finding "
          "is that this dataset is too small for reliable segment targeting; the best-supported "
          "action is to send the Mens email to everyone.", "",
          "### All dimensions (point estimates)", "",
          "Each policy is scored by averaging its segments, weighted by segment size. "
          "Mens-for-all scored the same way differs slightly depending on which dimension's "
          "segments are averaged over, so each row shows its own Mens-for-all value. "
          "'vs Mens-all' = policy minus the Mens-all column on the same row "
          "(computed from the rounded figures shown).", "",
          "| policy | dimension | levels | small cells (train) | in-sample: policy | in-sample: Mens-all | in-sample: vs Mens-all | held-out: policy | held-out: Mens-all | held-out: vs Mens-all | selected |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in policies.sort_values(["policy_type", "dimension"]).itertuples():
        L.append(f"| {r.policy_type} | {r.dimension} | {r.n_levels} | {r.n_small_cells_train} | "
                 f"{money(r.in_sample_incremental_per_1000)} | {money(r.in_sample_mens_all_per_1000)} | "
                 f"{money_diff(r.in_sample_incremental_per_1000, r.in_sample_mens_all_per_1000)} | "
                 f"{money(r.held_out_incremental_per_1000)} | {money(r.held_out_mens_all_per_1000)} | "
                 f"{money_diff(r.held_out_incremental_per_1000, r.held_out_mens_all_per_1000)} | "
                 f"{'yes' if r.selected else ''} |")
    L += ["", "Guarded selection is a tie (every version equals Mens-for-all), so the first "
          "dimension is shown; the choice carries no meaning."]

    for sel, grp in holdout.groupby("selected_policy", sort=False):
        L += ["", f"### Held-out comparison: {sel}", "",
              "Incremental revenue per 1,000 customers vs emailing no one. All money figures are "
              "point estimates; brackets are 95% bootstrap intervals (1,000 resamples of the "
              "held-out half). 'vs Mens-all' is the point estimate minus the Mens-all row. "
              f"Break-even cost uses the held-out half and the assumed {ASSUMED_GROSS_MARGIN:.0%} margin.", "",
              "| strategy | in-sample (point) | held-out (point) | held-out 95% bootstrap CI | emails per 1,000 | held-out vs Mens-all (point) | vs Mens-all 95% bootstrap CI | break-even cost per email (margin basis) |",
              "|---|---|---|---|---|---|---|---|"]
        mens_point = grp.loc[grp["strategy"] == "Email everyone (Mens)",
                             "held_out_incremental_per_1000"].iloc[0]
        for r in grp.itertuples():
            L.append(f"| {r.strategy} | {money(r.in_sample_incremental_per_1000)} | "
                     f"{money(r.held_out_incremental_per_1000)} | {money(r.held_out_ci_low)} to "
                     f"{money(r.held_out_ci_high)} | {r.emails_per_1000:,.0f} | "
                     f"{money_diff(r.held_out_incremental_per_1000, mens_point)} | {money(r.vs_mens_all_ci_low)} to "
                     f"{money(r.vs_mens_all_ci_high)} | {money(r.breakeven_cost_per_email_margin_basis, 4)} |")
        dim = grp["dimension"].iloc[0]
        ptype = grp["policy_type"].iloc[0]
        chosen = rules[(rules["dimension"] == dim) & (rules["policy_type"] == ptype)]
        L += ["", "Rules:", ""]
        L += [f"- {r.level}: {r.action}" + (" (small cell, fallback)" if r.small_cell_train and ptype == "guarded"
                                             else " (small cell)" if r.small_cell_train else "")
              for r in chosen.itertuples()]
    return "\n".join(L) + "\n"


def main() -> None:
    df = load_customers()
    df["arm"] = df["segment"].map(ARM_CODE).astype(int)

    print("Part A: segment effects...")
    eff = segment_effects(df)

    print(f"Part B: targeting ({N_BOOTSTRAP_POLICY:,} bootstrap resamples of the held-out half)...")
    is_train = split_halves(len(df))
    fallback = overall_best_action(df, is_train)
    policies, rules, cache = evaluate_dimensions(df, is_train, fallback)
    holdout = holdout_table(df, is_train, policies, cache)
    train_info = {"control_buyers_train": int(
        df.loc[is_train & (df["arm"] == CONTROL_ARM), "conversion"].sum())}

    OUTPUTS_DIR.mkdir(exist_ok=True)
    eff.to_csv(OUTPUTS_DIR / "segment_effects.csv", index=False)
    rules.to_csv(OUTPUTS_DIR / "targeting_rules.csv", index=False)
    policies.to_csv(OUTPUTS_DIR / "targeting_policies.csv", index=False)
    holdout.to_csv(OUTPUTS_DIR / "targeting_holdout.csv", index=False)

    update_results({
        "segments": {
            "note": EXPLORATORY_NOTE,
            "metrics_used": ["conversion_rate", "spend_per_customer"],
            "min_conversions_per_arm": MIN_CONVERSIONS_PER_ARM,
            "n_tests": len(eff),
            "n_survive_holm": int(eff["survives_holm"].sum()),
            "n_survive_bh": int(eff["survives_bh"].sum()),
            "n_small_cell": int(eff["small_cell"].sum()),
            "effects": eff.to_dict(orient="records"),
        },
        "targeting": {
            "method": ("Random 50/50 split; rules chosen on training half by lift in spend per "
                       "customer; dimension chosen by training-half result; scored on held-out half."),
            "split_seed": SPLIT_SEED,
            "n_train": int(is_train.sum()), "n_held_out": int((~is_train).sum()),
            "fallback_action": ARM_LABELS[fallback],
            "control_buyers_train": train_info["control_buyers_train"],
            "conclusion": ("Guarded policies fell back to Mens-for-all because there are too few "
                           "control buyers per segment within a half sample. The dataset is too "
                           "small for reliable segment targeting; send the Mens email to everyone."),
            "reporting_note": ("All money figures are point estimates; CIs are bootstrap percentiles. "
                               "Mens-for-all is scored with each dimension's own segment weights, so "
                               "it differs slightly by dimension; compare each policy with the "
                               "Mens-for-all value from the same dimension."),
            "n_bootstrap": N_BOOTSTRAP_POLICY,
            "policies_by_dimension": policies.to_dict(orient="records"),
            "rules": rules.to_dict(orient="records"),
            "held_out_comparison": holdout.to_dict(orient="records"),
        },
    })
    report = summary_markdown(eff, policies, rules, holdout, fallback, train_info)
    (OUTPUTS_DIR / "segments_summary.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
