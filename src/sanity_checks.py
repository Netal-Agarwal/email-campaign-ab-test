"""Phase 2: is the experiment trustworthy before we look at results?

Run from the project folder:
    python src/sanity_checks.py

1. Sample Ratio Mismatch (SRM): did each group get about 1/3 of customers?
2. Covariate balance: do the groups look alike on attributes measured
   BEFORE the emails went out (recency, past spend, channel, ...)?

Outputs (all numbers computed here):
    outputs/srm_check.csv
    outputs/covariate_balance_smd.csv
    outputs/covariate_balance_tests.csv
    outputs/sanity_checks.json
    outputs/sanity_checks.md
"""

import json

import pandas as pd
from scipy import stats

from config import (BINARY_COVARIATES, CATEGORICAL_COVARIATES, COMPARISONS,
                    GROUPS, NUMERIC_COVARIATES, OUTPUTS_DIR, SMD_THRESHOLD,
                    SRM_ALPHA, TABLE_NAME)
from db import get_engine
from stats_utils import srm_test, standardised_mean_diff


def load_covariates() -> pd.DataFrame:
    cols = ["segment"] + NUMERIC_COVARIATES + BINARY_COVARIATES + CATEGORICAL_COVARIATES
    sql = f"SELECT {', '.join(cols)} FROM {TABLE_NAME} ORDER BY customer_id"
    df = pd.read_sql(sql, get_engine())
    df["history"] = df["history"].astype(float)  # NUMERIC comes back as Decimal
    return df


# ---------- 1. Sample Ratio Mismatch ----------

def run_srm(df: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    counts = df["segment"].value_counts().reindex(GROUPS)
    result = srm_test(counts.values)
    result["groups"] = GROUPS
    result["alpha"] = SRM_ALPHA
    result["srm_detected"] = result["p_value"] < SRM_ALPHA

    table = pd.DataFrame({
        "group": GROUPS,
        "observed": result["observed"],
        "expected": result["expected"],
        "share": counts.values / counts.sum(),
    })
    return result, table


# ---------- 2a. Standardised mean differences ----------

def expand_covariates(df: pd.DataFrame) -> pd.DataFrame:
    """Turn each category into its own 0/1 column so every attribute
    can be compared with the same SMD formula."""
    dummies = pd.get_dummies(df[CATEGORICAL_COVARIATES], prefix_sep="=", dtype=int)
    return pd.concat([df[["segment"] + NUMERIC_COVARIATES + BINARY_COVARIATES], dummies], axis=1)


def smd_table(df: pd.DataFrame) -> pd.DataFrame:
    wide = expand_covariates(df)
    rows = []
    for covariate in wide.columns.drop("segment"):
        for group_a, group_b in COMPARISONS:
            a = wide.loc[wide["segment"] == group_a, covariate]
            b = wide.loc[wide["segment"] == group_b, covariate]
            smd = standardised_mean_diff(a, b)
            rows.append({
                "covariate": covariate,
                "comparison": f"{group_a} vs {group_b}",
                "mean_a": a.mean(),
                "mean_b": b.mean(),
                "smd": smd,
                "abs_smd": abs(smd),
                "balanced": abs(smd) < SMD_THRESHOLD,
            })
    return pd.DataFrame(rows)


# ---------- 2b. One overall test per attribute ----------

def balance_tests(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    # Categorical and 0/1 attributes: chi-square test of independence
    # (is the mix of categories the same in all three groups?)
    for col in BINARY_COVARIATES + CATEGORICAL_COVARIATES:
        crosstab = pd.crosstab(df["segment"], df[col])
        chi2, p, dof, _ = stats.chi2_contingency(crosstab)
        rows.append({"covariate": col, "test": "chi-square", "statistic": chi2,
                     "dof": dof, "p_value": p})
    # Numeric attributes: Kruskal-Wallis, which compares ranks, because
    # 'history' is heavily skewed and a mean-based test is sensitive to outliers
    for col in NUMERIC_COVARIATES:
        samples = [df.loc[df["segment"] == g, col] for g in GROUPS]
        h, p = stats.kruskal(*samples)
        rows.append({"covariate": col, "test": "Kruskal-Wallis", "statistic": h,
                     "dof": len(GROUPS) - 1, "p_value": p})
    return pd.DataFrame(rows)


# ---------- Reporting ----------

def build_summary(srm: dict, smd: pd.DataFrame, tests: pd.DataFrame) -> dict:
    worst = smd.loc[smd["abs_smd"].idxmax()]
    return {
        "n_customers": int(sum(srm["observed"])),
        "srm": srm,
        "balance": {
            "smd_threshold": SMD_THRESHOLD,
            "n_smd_checks": int(len(smd)),
            "n_smd_above_threshold": int((~smd["balanced"]).sum()),
            "max_abs_smd": float(worst["abs_smd"]),
            "max_abs_smd_covariate": worst["covariate"],
            "max_abs_smd_comparison": worst["comparison"],
            "n_overall_tests": int(len(tests)),
            "n_overall_tests_p_below_0_05": int((tests["p_value"] < 0.05).sum()),
            "overall_tests": tests.to_dict(orient="records"),
        },
    }


def write_markdown(summary: dict, srm_df: pd.DataFrame, tests: pd.DataFrame) -> str:
    srm, bal = summary["srm"], summary["balance"]
    verdict = "possible problem" if srm["srm_detected"] else "no mismatch detected"
    lines = [
        "# Phase 2: experiment sanity checks", "",
        "_Generated by src/sanity_checks.py. Thresholds are conventions set in src/config.py._", "",
        "## Sample Ratio Mismatch", "",
        "| group | observed | expected | share |", "|---|---|---|---|",
    ]
    lines += [f"| {r.group} | {r.observed:,} | {r.expected:,.1f} | {r.share:.2%} |"
              for r in srm_df.itertuples()]
    lines += ["",
              f"Chi-square = {srm['chi2']:.3f}, dof = {srm['dof']}, p = {srm['p_value']:.4f} "
              f"(alarm level {srm['alpha']}): **{verdict}**.", "",
              "## Covariate balance", "",
              f"- Standardised mean differences checked: {bal['n_smd_checks']} "
              f"(every attribute level x 3 comparisons)",
              f"- Above the {bal['smd_threshold']} threshold: {bal['n_smd_above_threshold']}",
              f"- Largest |SMD|: {bal['max_abs_smd']:.4f} "
              f"({bal['max_abs_smd_covariate']}, {bal['max_abs_smd_comparison']})", "",
              "Overall test per attribute (are all three groups alike?):", "",
              "| covariate | test | statistic | dof | p-value |", "|---|---|---|---|---|"]
    lines += [f"| {r.covariate} | {r.test} | {r.statistic:.3f} | {r.dof} | {r.p_value:.4f} |"
              for r in tests.itertuples()]
    lines += ["",
              f"Tests with p < 0.05: {bal['n_overall_tests_p_below_0_05']} of {bal['n_overall_tests']}. "
              "With several tests, one or two small p-values can appear by pure chance, "
              "so the SMDs (size of the gap) are the main guide.", ""]
    return "\n".join(lines)


def main() -> None:
    df = load_covariates()
    srm, srm_df = run_srm(df)
    smd = smd_table(df)
    tests = balance_tests(df)
    summary = build_summary(srm, smd, tests)

    OUTPUTS_DIR.mkdir(exist_ok=True)
    srm_df.to_csv(OUTPUTS_DIR / "srm_check.csv", index=False)
    smd.to_csv(OUTPUTS_DIR / "covariate_balance_smd.csv", index=False)
    tests.to_csv(OUTPUTS_DIR / "covariate_balance_tests.csv", index=False)
    (OUTPUTS_DIR / "sanity_checks.json").write_text(
        json.dumps(summary, indent=2, default=float), encoding="utf-8")
    report = write_markdown(summary, srm_df, tests)
    (OUTPUTS_DIR / "sanity_checks.md").write_text(report, encoding="utf-8")

    print(report)


if __name__ == "__main__":
    main()
