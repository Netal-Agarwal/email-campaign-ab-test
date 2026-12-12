"""Build the compact, aggregate-only payload sent to the LLM.

Everything comes from outputs/results.json (group-level results only: no
customer rows). Numbers are pre-formatted the way the memo should quote
them, so the model copies rather than calculates, and the validator can
trace every figure back to results.json.

The payload uses plain-English labels (a "fact sheet"), not code-style
field names, because models tend to copy field names into the prose.
"""

from config import MEMO_CONTEXT_FACTS, MENS, WOMENS


def pct(x: float, d: int = 2) -> str:
    return f"{x * 100:.{d}f}%"


def points(x: float, d: int = 2) -> str:
    """Absolute difference between two rates, in percentage points."""
    return f"{x * 100:.{d}f} percentage points"


def money(x: float, d: int = 2) -> str:
    return f"{'-' if x < 0 else ''}${abs(x):,.{d}f}"


def _test(results: dict, key: str, metric: str) -> dict:
    return next(t for t in results["tests"]
                if t["comparison_key"] == key and t["metric"] == metric)


def comparison_block(results: dict, key: str, a: str, b: str) -> dict:
    visit = _test(results, key, "visit_rate")
    conv = _test(results, key, "conversion_rate")
    spend = _test(results, key, "spend_per_customer")
    p = spend["p_holm"]
    return {
        f"Visit rate: {a} vs {b}": f"{pct(visit['value_a'])} vs {pct(visit['value_b'])}",
        "Visit rate difference (95% interval)":
            f"{points(visit['abs_diff'])} ({points(visit['abs_ci_low'])} to {points(visit['abs_ci_high'])})",
        f"Conversion rate: {a} vs {b}": f"{pct(conv['value_a'])} vs {pct(conv['value_b'])}",
        "Conversion rate difference (95% interval)":
            f"{points(conv['abs_diff'])} ({points(conv['abs_ci_low'])} to {points(conv['abs_ci_high'])})",
        f"Spend per customer: {a} vs {b}": f"{money(spend['value_a'])} vs {money(spend['value_b'])}",
        "Spend per customer difference (95% interval)":
            f"{money(spend['abs_diff'])} ({money(spend['abs_ci_low'])} to {money(spend['abs_ci_high'])})",
        "Spend difference, Holm-adjusted p-value": f"{p:.3f}" if p >= 0.001 else "below 0.001",
        "All three differences significant after Holm correction":
            "yes" if visit["significant_holm"] and conv["significant_holm"] and spend["significant_holm"] else "no",
    }


def economics_block(results: dict, key: str) -> dict:
    e = results["economics"][key]
    sens = [r for r in results["roi_sensitivity"] if r["comparison_key"] == key]
    return {
        "Break-even cost per email at the assumed margin (sending pays below this)":
            money(e["breakeven_cost_margin_basis"]),
        "Extra revenue per 1,000 emails (95% interval)":
            f"{money(e['incremental_revenue_per_1000'])} ({money(e['incremental_revenue_per_1000_ci_low'])} "
            f"to {money(e['incremental_revenue_per_1000_ci_high'])})",
        "Return on email spend at different assumed costs per email":
            ", ".join(f"{r['roi'] * 100:.0f}% at {money(r['assumed_cost_per_email'])}" for r in sens),
        "Net profit per 1,000 emails at the pessimistic stress-test cost (95% interval)":
            f"{money(e['net_profit_per_1000'])} ({money(e['net_profit_per_1000_ci_low'])} "
            f"to {money(e['net_profit_per_1000_ci_high'])})",
    }


def targeting_block(results: dict) -> dict:
    t, s = results["targeting"], results["segments"]
    naive = next(p for p in t["policies_by_dimension"] if p["policy_type"] == "naive" and p["selected"])
    return {
        "Segment tests run (each segment level x 2 emails x 2 metrics; this is a count of tests, not segments)":
            s["n_tests"],
        "Tests still significant after the strict Holm correction": s["n_survive_holm"],
        "Tests significant after the gentler Benjamini-Hochberg correction": s["n_survive_bh"],
        "Tests resting on too few buyers to trust": s["n_small_cell"],
        "No-email buyers in the half of customers used to choose targets": t["control_buyers_train"],
        "Over-fitting example: a rule picking the best email for each past-spend band": (
            f"on the customers it was built from it beat 'Mens email to everyone' by "
            f"{money(naive['in_sample_vs_mens_all_per_1000'])} per 1,000 customers; on fresh customers "
            f"it fell short of it by {money(abs(naive['held_out_vs_mens_all_per_1000']))} per 1,000 customers"),
        "Conclusion": t["conclusion"],
        "Caution": s["note"],
    }


def build_payload(results: dict) -> dict:
    a = results["assumptions"]
    gm = results["group_metrics"]
    groups = results["meta"]["groups"]
    return {
        "context": dict(MEMO_CONTEXT_FACTS),
        "The test": {
            "Data": results["meta"]["dataset"],
            "Customers": f"{results['meta']['n_customers']:,}, randomly split into three groups",
            "What 'Mens' and 'Womens' mean": (
                "the merchandise featured in the email (men's or women's merchandise), NOT the "
                "recipient's gender. Customers were assigned to emails at random, and gender is "
                "not in the data."),
            "Group sizes": ", ".join(f"{g} {int(gm[g]['customers']):,}" for g in groups),
            "Outcomes tracked for": f"{MEMO_CONTEXT_FACTS['tracking_period_weeks']} weeks after the email",
            "Was the split fair?": (
                "yes: group sizes were as planned and the groups looked alike on past behaviour"
                if not results["sanity_checks"]["srm_detected"]
                and results["sanity_checks"]["n_smd_above_threshold"] == 0
                else "no: see the sanity checks"),
            "Multiple testing": results["meta"]["multiple_testing"],
        },
        "Mens email vs no email": comparison_block(results, "mens_vs_control", "Mens email", "no email"),
        "Womens email vs no email": comparison_block(results, "womens_vs_control", "Womens email", "no email"),
        "Mens email vs Womens email": comparison_block(results, "mens_vs_womens", "Mens email", "Womens email"),
        "Spend per buyer": results["spend_per_converter"]["note"],
        "Is it worth sending?": {
            "Gross margin": f"{a['gross_margin']['value'] * 100:.0f}%, ASSUMED (not in the data)",
            "Pessimistic stress-test cost per email":
                f"{money(a['stress_test_cost_per_email']['value'])}, ASSUMED and deliberately high",
            MENS: economics_block(results, "mens_vs_control"),
            WOMENS: economics_block(results, "womens_vs_control"),
        },
        "Who should get it?": targeting_block(results),
    }


def to_fact_sheet(payload: dict) -> str:
    """Render the payload as indented plain-text bullets for the prompt."""
    lines = []

    def walk(obj, depth):
        for k, v in obj.items():
            pad = "  " * depth
            if isinstance(v, dict):
                lines.append(f"{pad}- {k}:")
                walk(v, depth + 1)
            else:
                lines.append(f"{pad}- {k}: {v}")

    for section, content in payload.items():
        if section == "context":
            continue
        lines.append(f"\n{section}")
        walk(content, 0) if isinstance(content, dict) else lines.append(f"- {content}")
    return "\n".join(lines).strip()
