"""Phase 9: write README.md and reports/memo.md from templates.

Run from the project folder:
    python src/build_docs.py

The wording lives in docs/*.template.md. Every result in them is a
{{placeholder}}, filled in here from the saved outputs, so a number in the
README can never drift away from the analysis. To change the text, edit the
template and rerun this script, not the finished file.
"""

import json
import re

import pandas as pd

from config import CONTROL, MENS, OUTPUTS_DIR, PROJECT_ROOT, REPORTS_DIR, WOMENS
from results_store import load_results

DOCS_DIR = PROJECT_ROOT / "docs"
PLACEHOLDER_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")


# ---------- Formatting ----------

def money(x: float, decimals: int = 2, currency: str = "$") -> str:
    return f"{'-' if x < 0 else ''}{currency}{abs(x):,.{decimals}f}"


def pct(x: float, decimals: int = 2) -> str:
    return f"{x:.{decimals}%}"


def points(x: float) -> str:
    """Gap between two rates, in percentage points."""
    return f"{x * 100:.2f}"


def p_text(p: float) -> str:
    return "below 0.001" if p < 0.001 else f"{p:.3f}"


# ---------- Values, by topic ----------

def test_values(r: dict) -> dict:
    short = {MENS: "mens", WOMENS: "womens", CONTROL: "control"}
    pair = {"mens_vs_control": "mc", "womens_vs_control": "wc", "mens_vs_womens": "mw"}
    metric = {"visit_rate": "visit", "conversion_rate": "conv", "spend_per_customer": "spend"}
    out = {"n_customers": f"{r['meta']['n_customers']:,}",
           "n_tests": len(r["tests"]),
           "n_significant": sum(t["significant_holm"] for t in r["tests"]),
           "n_bootstrap": f"{r['meta']['n_bootstrap']:,}",
           "srm_p": f"{r['sanity_checks']['srm_p_value']:.2f}",
           "max_smd": f"{r['sanity_checks']['max_abs_smd']:.3f}",
           "smd_threshold": r["sanity_checks"]["smd_threshold"]}
    for group, g in short.items():
        m, iv = r["group_metrics"][group], r["group_intervals"][group]["spend_per_customer"]
        out |= {f"{g}_n": f"{int(m['customers']):,}", f"{g}_buyers": int(m["conversions"]),
                f"{g}_visit": pct(m["visit_rate"]), f"{g}_conv": pct(m["conversion_rate"]),
                f"{g}_spend": money(m["spend_per_customer"]),
                f"{g}_spend_low": money(iv["ci_low"]), f"{g}_spend_high": money(iv["ci_high"]),
                f"{g}_per_buyer": money(m["spend_per_converter"])}
    for t in r["tests"]:
        key = f"{pair[t['comparison_key']]}_{metric[t['metric']]}"
        fmt = money if t["metric"] == "spend_per_customer" else points
        out |= {f"{key}_diff": fmt(t["abs_diff"]), f"{key}_low": fmt(t["abs_ci_low"]),
                f"{key}_high": fmt(t["abs_ci_high"]), f"{key}_p": p_text(t["p_holm"])}
    return out


def money_values(r: dict) -> dict:
    margin = r["assumptions"]["gross_margin"]["value"]
    out = {"margin": pct(margin, 0),
           "stress_cost": money(r["assumptions"]["stress_test_cost_per_email"]["value"])}
    for key, g in [("mens_vs_control", "mens"), ("womens_vs_control", "womens")]:
        e = r["economics"][key]
        low, high = e["incremental_revenue_per_1000_ci_low"], e["incremental_revenue_per_1000_ci_high"]
        out |= {f"{g}_breakeven": money(e["breakeven_cost_margin_basis"]),
                # Same formula as the break-even itself, applied to the interval ends
                f"{g}_breakeven_low": money(low / 1000 * margin),
                f"{g}_breakeven_high": money(high / 1000 * margin),
                f"{g}_rev1000": money(e["incremental_revenue_per_1000"], 0),
                f"{g}_rev1000_low": money(low, 0), f"{g}_rev1000_high": money(high, 0),
                f"{g}_net": money(e["net_profit_per_1000"], 0),
                f"{g}_net_low": money(e["net_profit_per_1000_ci_low"], 0),
                f"{g}_net_high": money(e["net_profit_per_1000_ci_high"], 0)}
        rows = sorted((x for x in r["roi_sensitivity"] if x["comparison_key"] == key),
                      key=lambda x: x["assumed_cost_per_email"])
        for i, row in enumerate(rows, start=1):
            out |= {f"cost_{i}": money(row["assumed_cost_per_email"]),
                    f"{g}_roi_{i}": pct(row["roi"], 0)}
    return out


def targeting_values(r: dict) -> dict:
    seg, tg = r["segments"], r["targeting"]
    hold = pd.read_csv(OUTPUTS_DIR / "targeting_holdout.csv")
    rule = hold[(hold["policy_type"] == "naive") & hold["strategy"].str.startswith("naive")].iloc[0]
    policy = next(p for p in tg["policies_by_dimension"]
                  if p["policy_type"] == "naive" and p["dimension"] == rule["dimension"])
    return {"seg_tests": seg["n_tests"], "seg_holm": seg["n_survive_holm"], "seg_bh": seg["n_survive_bh"],
            "seg_small": seg["n_small_cell"], "min_buyers": seg["min_conversions_per_arm"],
            "n_half": f"{tg['n_train']:,}", "control_buyers_train": tg["control_buyers_train"],
            "n_dimensions": len({p["dimension"] for p in tg["policies_by_dimension"]}),
            "rule_levels": policy["n_levels"],
            "rule_gain": money(policy["in_sample_vs_mens_all_per_1000"], 0),
            "rule_loss": money(abs(policy["held_out_vs_mens_all_per_1000"]), 0),
            "rule_diff_low": money(rule["vs_mens_all_ci_low"], 0),
            "rule_diff_high": money(rule["vs_mens_all_ci_high"], 0),
            "mens_all_train": money(policy["in_sample_mens_all_per_1000"], 0),
            "mens_all_held": money(policy["held_out_mens_all_per_1000"], 0)}


def olist_values(r: dict) -> dict:
    ed = r["experiment_design"]
    rec, value = ed["recommended_design"], ed["recommended_design"]["value_check"]
    base = json.loads((OUTPUTS_DIR / "olist_baseline.json").read_text(encoding="utf-8"))
    b, chk = base["baseline"], base["checks"]
    return {"olist_threshold": money(chk["high_value_threshold"], 2, "R$"),
            "olist_segment_size": f"{chk['promising_segment_size']:,}",
            "olist_all_rate": pct(chk["all_customers_180d_repeat_rate"]),
            "olist_contact_day": ed["eligibility"]["contact_day"],
            "olist_window": ed["eligibility"]["repeat_window_days_from_first_order"],
            "olist_eligible": f"{b['eligible_customers']:,}",
            "olist_repeaters": b["eligible_repeaters_day31_to_180"],
            "olist_prefilter_rate": pct(b["high_value_repeat_rate_180d_no_day30_filter"]),
            "olist_base": pct(rec["baseline"]), "olist_target": pct(rec["target_rate"]),
            "olist_mde": f"{rec['mde_pp']:g}", "olist_split": rec["split"],
            "olist_n": f"{rec['n_total']:,}", "olist_n_campaign": f"{rec['n_campaign']:,}",
            "olist_n_holdout": f"{rec['n_holdout']:,}",
            "olist_power": pct(ed["settings"]["power"], 0),
            "olist_enrol": f"{rec['main']['enrolment_months']:.1f}",
            "olist_total": f"{rec['main']['total_duration_months']:.1f}",
            "olist_total_slow": f"{rec['slower']['total_duration_months']:.1f}",
            "olist_offer_max": money(value["max_offer_cost_per_customer_revenue_basis_brl"], 2, "R$"),
            "olist_offer_margin": money(value["max_offer_cost_per_customer_at_assumed_margin_brl"], 2, "R$"),
            "olist_margin": pct(value["assumed_margin"], 0)}


def build_values() -> dict:
    r = load_results()
    return {k: str(v) for k, v in (test_values(r) | money_values(r) | targeting_values(r)
                                   | olist_values(r)).items()}


# ---------- Rendering ----------

def render(template: str, values: dict) -> str:
    """Fill in the placeholders; an unknown name is an error, never left blank."""
    unknown = sorted({m for m in PLACEHOLDER_RE.findall(template) if m not in values})
    if unknown:
        raise KeyError(f"No value for: {', '.join(unknown)}")
    return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], template)


DOCUMENTS = {"README.template.md": PROJECT_ROOT / "README.md",
             "memo.template.md": REPORTS_DIR / "memo.md"}


def main() -> None:
    values = build_values()
    for name, target in DOCUMENTS.items():
        note = f"<!-- Built by src/build_docs.py from docs/{name}. Edit the template, not this file. -->\n\n"
        text = render((DOCS_DIR / name).read_text(encoding="utf-8"), values)
        target.write_text(note + text, encoding="utf-8")
        print(f"Wrote {target.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
