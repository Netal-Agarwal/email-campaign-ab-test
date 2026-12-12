"""Streamlit app for the Hillstrom email A/B test.

Run from the project folder:  streamlit run app/streamlit_app.py

It only reads saved files in outputs/ and reports/. No database, no API
calls and no secrets, so it runs the same locally and on Streamlit Cloud.
"""

import pandas as pd
import streamlit as st

from app_data import (GROUP_COLOURS, NEUTRAL, display_label, group_name, load_csv, load_json,
                      load_memo, load_results, load_validation_report, money, pct)
from app_logic import design_for, live_economics, sending_verdict
from charts import dot_whisker, lines_with_band

st.set_page_config(page_title="Email campaign A/B test", layout="wide")

R = load_results()
GROUPS = R["meta"]["groups"]                          # Mens, Womens, No E-Mail
COLOURS = {group_name(g): GROUP_COLOURS[g] for g in GROUPS}
MENS, WOMENS, CONTROL = GROUPS
CI_NOTE = "Dots are estimates; lines show the 95% confidence interval."


def comparison_label(a: str, b: str) -> str:
    return f"{group_name(a)} vs {group_name(b)}"


# ---------------------------------------------------------------- Overview
def overview_tab():
    st.header("Did the emails work?")
    st.write(
        f"{R['meta']['dataset']}. {R['meta']['n_customers']:,} customers of a US retailer were "
        "randomly split into three groups: one got an email featuring men's merchandise, one got "
        "an email featuring women's merchandise, and one got no email. Visits, purchases and spend "
        "were tracked for the following two weeks.")
    st.caption("'Mens' and 'Womens' mean the merchandise in the email, not the customer's gender. "
               "Gender is not in the data.")

    gm = R["group_metrics"]
    cols = st.columns(3)
    for col, g in zip(cols, GROUPS):
        with col.container(border=True):
            st.markdown(f"<span style='color:{GROUP_COLOURS[g]}'>&#9679;</span> **{group_name(g)}**",
                        unsafe_allow_html=True)
            st.metric("Customers", f"{int(gm[g]['customers']):,}")
            st.metric("Visit rate", pct(gm[g]["visit_rate"]))
            st.metric("Spend per customer", money(gm[g]["spend_per_customer"]))

    st.subheader("Was the split fair?")
    sc = R["sanity_checks"]
    c1, c2 = st.columns(2)
    c1.metric("Sample ratio check, p-value", f"{sc['srm_p_value']:.4f}",
              help="Chi-square test of whether group sizes match a random three-way split. "
                   "Only a very small p-value (below 0.001) would be a warning.")
    c2.metric("Largest standardised difference in customer attributes", f"{sc['max_abs_smd']:.4f}",
              help=f"Below {sc['smd_threshold']} means the groups look alike before the email.")
    verdict = "no sign of a broken split" if not sc["srm_detected"] else "a possible problem with the split"
    st.write(f"Group sizes and customer attributes are balanced: {verdict}. "
             f"{sc['n_smd_above_threshold']} attributes exceed the {sc['smd_threshold']} threshold.")

    st.subheader("Limitations")
    st.markdown(
        "- The data is from 2008 and from one US retailer.\n"
        "- Gross margin and cost per email are assumptions, not data (see the Results tab).\n"
        "- Segment results are exploratory.")


# ---------------------------------------------------------------- Results
METRICS = {"visit_rate": ("Visit rate", ".1%"), "conversion_rate": ("Conversion rate", ".2%"),
           "spend_per_customer": ("Spend per customer", "$.2f")}


def group_frame(metric: str) -> pd.DataFrame:
    rows = []
    for g in GROUPS:
        iv = R["group_intervals"][g][metric]
        rows.append({"Group": group_name(g), **iv})
    return pd.DataFrame(rows)


def diff_frame(metric: str) -> pd.DataFrame:
    rows = []
    for t in R["tests"]:
        if t["metric"] == metric:
            rows.append({"Comparison": comparison_label(t["group_a"], t["group_b"]),
                         "value": t["abs_diff"], "ci_low": t["abs_ci_low"],
                         "ci_high": t["abs_ci_high"], "p_holm": t["p_holm"]})
    return pd.DataFrame(rows)


def results_tab():
    differences_section()
    groups_section()
    worth_sending_section()


def differences_section():
    st.header("Differences between groups")
    st.write("This is the main result. Each line is the 95% interval of the difference itself. If it "
             "does not cross zero, the difference is statistically significant at the 5% level.")
    metric = st.radio("Metric", list(METRICS), format_func=lambda m: METRICS[m][0],
                      horizontal=True, index=2)
    title, fmt = METRICS[metric]
    df = diff_frame(metric)
    tip = ["Comparison:N", alt_tip("value", "Difference", fmt), alt_tip("ci_low", "95% low", fmt),
           alt_tip("ci_high", "95% high", fmt), alt_tip("p_holm", "Holm-adjusted p", ".2g")]
    st.altair_chart(dot_whisker(df, "Comparison", "Comparison",
                                {c: NEUTRAL for c in df["Comparison"]}, f"Difference in {title.lower()}",
                                fmt, tip, height=150, zero_line=True, legend=False),
                    width="stretch")

    mw = df[df["Comparison"] == comparison_label(MENS, WOMENS)].iloc[0]
    excludes_zero = mw["ci_low"] > 0 or mw["ci_high"] < 0
    reading = ("It excludes zero, so the Mens email did better, but the size of its advantage is uncertain."
               if mw["ci_low"] > 0 else
               "It excludes zero, so the Womens email did better, but the size of its advantage is uncertain."
               if excludes_zero else "It includes zero, so this test does not show which email did better.")
    st.write(f"**Mens email vs Womens email:** the difference in {title.lower()} is "
             f"{fmt_diff(mw['value'], fmt)}, with a 95% interval of {fmt_diff(mw['ci_low'], fmt)} to "
             f"{fmt_diff(mw['ci_high'], fmt)}. {reading}")

    table = df.assign(**{
        "Difference": df["value"].map(lambda v: fmt_diff(v, fmt)),
        "95% interval": [f"{fmt_diff(lo, fmt)} to {fmt_diff(hi, fmt)}" for lo, hi in zip(df.ci_low, df.ci_high)],
        "Holm-adjusted p": df["p_holm"].map(lambda p: f"{p:.2g}")})
    st.dataframe(table[["Comparison", "Difference", "95% interval", "Holm-adjusted p"]],
                 hide_index=True, width="stretch")
    st.caption("The dashed line is zero (no difference). " + R["meta"]["multiple_testing"] + ". "
               "The p-value is the probability of seeing a difference at least this large if the "
               "email truly had no effect. The intervals are not adjusted for multiple tests.")


def groups_section():
    st.subheader("Each group on its own (context)")
    cols = st.columns(3)
    for col, (metric, (title, fmt)) in zip(cols, METRICS.items()):
        with col:
            st.markdown(f"**{title}**")
            tip = ["Group:N", alt_tip("value", title, fmt), alt_tip("ci_low", "95% low", fmt),
                   alt_tip("ci_high", "95% high", fmt)]
            st.altair_chart(dot_whisker(group_frame(metric), "Group", "Group", COLOURS, title, fmt,
                                        tip, height=150, legend=False), width="stretch")
    st.caption(CI_NOTE + " These show how precisely each group is measured. Do not use them to compare "
               "groups: two groups' intervals can overlap even when the difference between them is "
               "significant. Use the differences above for that.")

    with st.expander("Spend per buyer (descriptive only)"):
        spc = R["spend_per_converter"]
        st.write(spc["note"])
        st.dataframe(pd.DataFrame({"Group": [group_name(g) for g in GROUPS],
                                   "Spend per buyer": [money(spc["by_group"][g]) for g in GROUPS]}),
                     hide_index=True)


def worth_sending_section():
    st.subheader("Is it worth sending?")
    a = R["assumptions"]
    with st.container(border=True):
        st.markdown("**Assumptions (not in the data)**: change them to see how the answer moves.")
        c1, c2 = st.columns(2)
        margin_pct = c1.slider("Assumed gross margin (%)", 10, 80, round(a["gross_margin"]["value"] * 100), 5,
                               format="%d%%", help="Share of extra revenue kept as profit. Project default "
                               f"{a['gross_margin']['value']:.0%}, set in src/config.py.")
        margin = margin_pct / 100
        cost = c2.slider("Assumed cost per email ($)", 0.00, 0.50,
                         float(a["stress_test_cost_per_email"]["value"]), 0.01, format="$%.2f",
                         help="Project default is a deliberately pessimistic stress test; "
                              "typical sending costs are not in the data.")

    econ = {g: R["economics"][key] for g, key in [(MENS, "mens_vs_control"), (WOMENS, "womens_vs_control")]}
    live = {g: live_economics(e["lift_per_customer"], (e["incremental_revenue_per_1000_ci_low"],
                                                      e["incremental_revenue_per_1000_ci_high"]), margin, cost)
            for g, e in econ.items()}

    cols = st.columns(2)
    for col, g in zip(cols, econ):
        v = live[g]
        with col.container(border=True):
            st.markdown(f"<span style='color:{GROUP_COLOURS[g]}'>&#9679;</span> **{group_name(g)}**",
                        unsafe_allow_html=True)
            st.metric(f"Break-even cost per email at {margin:.0%} margin", money(v["breakeven_cost"]))
            st.write(f"At {money(cost)} per email, {sending_verdict(v['net_per_1000'], v['net_per_1000_ci'])}. "
                     f"Net profit per 1,000 emails: "
                     f"{money(v['net_per_1000'])} (95% interval {money(v['net_per_1000_ci'][0])} "
                     f"to {money(v['net_per_1000_ci'][1])})"
                     + (f", return on email spend {v['roi']:.0%}." if v["roi"] is not None else "."))

    curve = []
    for g, e in econ.items():
        for c in [i / 100 for i in range(0, 51)]:
            v = live_economics(e["lift_per_customer"], (e["incremental_revenue_per_1000_ci_low"],
                                                        e["incremental_revenue_per_1000_ci_high"]), margin, c)
            curve.append({"Email": group_name(g), "cost": c, "value": v["net_per_1000"],
                          "ci_low": v["net_per_1000_ci"][0], "ci_high": v["net_per_1000_ci"][1]})
    st.markdown(f"**Net profit per 1,000 emails by cost per email, at an assumed {margin:.0%} margin**")
    st.altair_chart(lines_with_band(pd.DataFrame(curve), "cost", "Email",
                                    {group_name(g): GROUP_COLOURS[g] for g in econ},
                                    "Cost per email", "Net profit per 1,000 emails", "$.2f", "$,.0f",
                                    marker_x=cost, height=280), width="stretch")
    st.caption("Shaded bands are 95% intervals (bootstrap). The dashed line is the cost you picked. "
               "Each line crosses zero at its break-even cost.")


def alt_tip(field: str, title: str, fmt: str):
    import altair as alt
    return alt.Tooltip(f"{field}:Q", title=title, format=fmt)


def fmt_diff(v: float, fmt: str) -> str:
    """A gap between two rates is in percentage points, not per cent."""
    return money(v) if fmt.startswith("$") else f"{v * 100:.2f} pts"


# ---------------------------------------------------------------- Segments
SMALL, OK = "Too few buyers (under 30)", "Enough buyers"


def segments_tab():
    seg = R["segments"]
    st.header("Who responds best? (exploratory)")
    st.write(f"{seg['n_tests']} tests were run across customer groups, so some will look "
             f"significant by chance. {seg['n_survive_holm']} survive Holm correction (strict) and "
             f"{seg['n_survive_bh']} survive Benjamini-Hochberg (looser). {seg['n_small_cell']} rest "
             f"on fewer than {seg['min_conversions_per_arm']} buyers in a group and are faded below.")

    eff = load_csv("segment_effects.csv")
    c1, c2 = st.columns(2)
    dims = list(dict.fromkeys(eff["dimension"]))
    dim = c1.selectbox("Split customers by", dims, format_func=lambda d: d.replace("_", " ").capitalize())
    metric = c2.radio("Metric", ["spend_per_customer", "conversion_rate"], horizontal=True,
                      format_func=lambda m: METRICS[m][0])
    title, fmt = METRICS[metric]

    sub = eff[(eff["dimension"] == dim) & (eff["metric"] == metric)].copy()
    sub["Segment"] = sub["level"].map(display_label)
    sub["Email"] = sub["treatment"].map(group_name)
    sub["Buyers"] = sub["small_cell"].map({True: SMALL, False: OK})
    sub = sub.rename(columns={"abs_diff": "value", "abs_ci_low": "ci_low", "abs_ci_high": "ci_high"})
    tip = ["Segment:N", "Email:N", alt_tip("value", "Lift vs no email", fmt),
           alt_tip("ci_low", "95% low", fmt), alt_tip("ci_high", "95% high", fmt),
           alt_tip("p_holm", "Holm p", ".2g"), alt_tip("p_bh", "BH p", ".2g"), "Buyers:N"]
    colours = {group_name(MENS): GROUP_COLOURS[MENS], group_name(WOMENS): GROUP_COLOURS[WOMENS]}
    st.altair_chart(dot_whisker(sub, "Segment", "Email", colours, f"Lift in {title.lower()} vs no email",
                                fmt, tip, height=70 * sub["Segment"].nunique(), zero_line=True,
                                y_offset="Email", opacity_field="Buyers", opacity_domain=[OK, SMALL]),
                    width="stretch")
    st.caption(CI_NOTE + " Intervals are not adjusted for the many tests; use the adjusted p-values.")

    show = sub.assign(**{
        "Lift": sub["value"].map(lambda v: fmt_diff(v, fmt)),
        "95% interval": [f"{fmt_diff(lo, fmt)} to {fmt_diff(hi, fmt)}" for lo, hi in zip(sub.ci_low, sub.ci_high)],
        "Holm p": sub["p_holm"].map(lambda p: f"{p:.2g}"), "BH p": sub["p_bh"].map(lambda p: f"{p:.2g}"),
        "Survives Holm": sub["survives_holm"].map({True: "yes", False: "no"}),
        "Survives BH": sub["survives_bh"].map({True: "yes", False: "no"})})
    st.dataframe(show[["Segment", "Email", "Lift", "95% interval", "Holm p", "BH p", "Survives Holm",
                       "Survives BH", "Buyers"]], hide_index=True, width="stretch")

    targeting_section()


def targeting_section():
    tg = R["targeting"]
    st.subheader("Does targeting beat emailing everyone?")
    st.write(f"Rules were built on one random half of the customers ({tg['n_train']:,}) and scored on "
             f"the other half ({tg['n_held_out']:,}). The building half had only "
             f"{tg['control_buyers_train']} buyers in the no-email group, spread across all segments.")

    hold = load_csv("targeting_holdout.csv")
    naive = hold[hold["policy_type"] == "naive"].copy()
    dim = naive["dimension"].iloc[0]
    strategy_names = {"Email everyone (Mens)": group_name(MENS) + " to everyone",
                      "Email everyone (Womens)": group_name(WOMENS) + " to everyone",
                      "Email no one": "No email"}
    rule_name = f"Best rule by {dim.replace('_', ' ')}"
    naive["Strategy"] = naive["strategy"].map(lambda s: strategy_names.get(s, rule_name))
    naive = naive.rename(columns={"held_out_incremental_per_1000": "value",
                                  "held_out_ci_low": "ci_low", "held_out_ci_high": "ci_high"})
    colours = {strategy_names["Email everyone (Mens)"]: GROUP_COLOURS[MENS],
               strategy_names["Email everyone (Womens)"]: GROUP_COLOURS[WOMENS],
               strategy_names["Email no one"]: GROUP_COLOURS[CONTROL]}
    colours = {**{s: NEUTRAL for s in naive["Strategy"] if s not in colours}, **colours}
    tip = ["Strategy:N", alt_tip("in_sample_incremental_per_1000", "Building half", "$,.2f"),
           alt_tip("value", "Fresh half", "$,.2f"), alt_tip("ci_low", "95% low", "$,.2f"),
           alt_tip("ci_high", "95% high", "$,.2f")]
    st.markdown(f"**Extra revenue per 1,000 customers on the fresh half: best rule by "
                f"{dim.replace('_', ' ')} vs simple strategies**")
    st.altair_chart(dot_whisker(naive, "Strategy", "Strategy", colours, "Extra revenue per 1,000 customers",
                                "$,.0f", tip, height=170, zero_line=True, legend=False),
                    width="stretch")

    rule = naive.iloc[0]
    st.write(f"This rule looked {money(rule['in_sample_incremental_per_1000'] - naive.iloc[1]['in_sample_incremental_per_1000'])} "
             f"better than emailing everyone with the Mens email on the half it was built on, but "
             f"{money(abs(rule['held_out_vs_mens_all_per_1000']))} worse on fresh customers. "
             "That gap is over-fitting: picking the best-looking rule also picks up luck.")
    st.info("The data is too small for reliable segment targeting. Rules with a minimum of buyers "
            "per segment always fell back to sending the Mens email to everyone.")


# ---------------------------------------------------------------- Calculator
def calculator_tab():
    ed = R["experiment_design"]
    rec = ed["recommended_design"]
    st.header("Sample-size calculator")
    st.write("Plan a follow-up test: how many customers, and how long, to detect a given lift in a "
             "conversion rate? Defaults are the recommended design for the Olist second-purchase "
             "campaign (see outputs/experiment_design.md).")

    sizes = load_csv("olist_sample_size.csv")
    follow_up = float(sizes["follow_up_months"].iloc[0])
    splits = ed["settings"]["splits"]
    inflows = ed["monthly_inflow"]

    c1, c2, c3 = st.columns(3)
    baseline_pct = c1.number_input("Baseline conversion rate (%)", 0.1, 50.0,
                                   round(rec["baseline"] * 100, 2), 0.01, format="%.2f")
    mde_pp = c2.number_input("Lift to detect (percentage points)", 0.1, 20.0, float(rec["mde_pp"]), 0.1,
                             format="%.1f")
    split = c3.selectbox("Campaign / hold-out split", list(splits), index=list(splits).index(rec["split"]))
    c4, c5, c6 = st.columns(3)
    alpha = c4.selectbox("Significance level", [0.01, 0.05, 0.10], index=1)
    power = c5.selectbox("Power", [0.80, 0.90], index=0)
    inflow_name = c6.selectbox("New eligible customers per month", list(inflows) + ["Custom"],
                               index=list(inflows).index(ed["main_inflow"]))
    inflow = (st.number_input("Custom monthly inflow", 10, 1_000_000, 2000, 100)
              if inflow_name == "Custom" else inflows[inflow_name])

    # Use the exact saved baseline when the box still shows its rounded value
    baseline = rec["baseline"] if abs(baseline_pct - rec["baseline"] * 100) < 0.005 else baseline_pct / 100
    try:
        d = design_for(baseline, mde_pp, splits[split], alpha, power, inflow, follow_up)
    except ValueError as err:
        st.error(str(err))
        return

    m = st.columns(4)
    m[0].metric("Total customers", f"{d['n_total']:,}")
    m[1].metric("Campaign / hold-out", f"{d['n_treatment']:,} / {d['n_control']:,}")
    m[2].metric("Months of enrolment", f"{d['enrolment_months']:.1f}")
    m[3].metric("Total months incl. follow-up", f"{d['total_duration_months']:.1f}")
    st.caption(f"Detects {pct(baseline)} to {pct(d['target_rate'])}, two-sided test. Total time adds "
               f"{follow_up:.1f} months of follow-up after the last customer joins.")

    # Floats read back from CSV can differ in the last digits, so compare loosely
    saved = sizes[((sizes["baseline"] - baseline).abs() < 1e-9) & ((sizes["mde_pp"] - mde_pp).abs() < 1e-9)
                  & (sizes["split"] == split) & ((sizes["monthly_inflow"] - inflow).abs() < 1e-6)]
    if alpha == ed["settings"]["alpha"] and power == ed["settings"]["power"] and len(saved):
        same = int(saved["n_total"].iloc[0]) == d["n_total"]
        st.success("Matches the saved table (olist_sample_size.csv) for these inputs." if same
                   else "Does not match the saved table: rerun src/run_experiment_design.py.")

    with st.expander("How the split changes the answer"):
        rows = [{"Split": s, **design_for(baseline, mde_pp, share, alpha, power, inflow, follow_up)}
                for s, share in splits.items()]
        st.dataframe(pd.DataFrame(rows).assign(**{
            "Total customers": lambda x: x["n_total"].map("{:,}".format),
            "Months of enrolment": lambda x: x["enrolment_months"].round(1),
            "Total months": lambda x: x["total_duration_months"].round(1)})[
            ["Split", "Total customers", "Months of enrolment", "Total months"]],
            hide_index=True, width="stretch")
        st.write("An uneven split needs more customers in total, but keeps most of them getting "
                 "the campaign.")


# ---------------------------------------------------------------- AI memo
def memo_tab():
    v = load_json("memo_validation.json")
    st.header("Manager memo (AI-written, number-checked)")
    st.write("This memo was written in advance by an AI model from a fact sheet of aggregate results, then "
             "every number in it was checked against the saved results. The app shows the saved "
             "memo; it does not call any AI service.")
    status = v["status"]
    (st.success if status == "PASS" else st.error)(
        f"Number check: {status}. {v['n_numbers_checked']} numbers checked, {v['n_mismatches']} mismatches.")
    with st.container(border=True):
        st.markdown(load_memo())
    with st.expander("Full validation report"):
        st.markdown(load_validation_report())


tabs = st.tabs(["Overview", "Results", "Segments", "Sample-size calculator", "AI memo"])
with tabs[0]:
    overview_tab()
with tabs[1]:
    results_tab()
with tabs[2]:
    segments_tab()
with tabs[3]:
    calculator_tab()
with tabs[4]:
    memo_tab()
