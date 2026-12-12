"""Phase 6, step 1: baseline and inflow for an Olist second-purchase test.

Run from the project folder (needs OLIST_DB_NAME in .env):
    python src/olist_baseline.py

READ-ONLY: connects with default_transaction_read_only=on and runs SELECTs only.

Eligible customer (identifiable at contact time, day 30):
  - first-time customer whose first purchase date is in the Olist 180-day
    cohort (2017-01-01 to 2018-03-04, the README cut-off), and
  - first-day product value at or above the Olist "high-value" threshold
    (the lowest monetary value with m_score >= 4, i.e. the top 40% boundary
    from the Olist RFM scoring), and
  - no second purchase (on a later calendar day) by day 30.
Baseline = share of eligible customers with a second purchase within 180
days of the FIRST ORDER (Olist definition), i.e. between day 31 and day 180.

Outputs:
    outputs/olist_baseline.json
    outputs/olist_monthly_inflow.csv
"""

import json

import pandas as pd
from sqlalchemy import text

from config import OLIST_IMPACT_CSV, OUTPUTS_DIR, SQL_DIR
from db import get_olist_readonly_engine
from results_store import to_builtin

CONTACT_DAY = 30          # contact happens on day 30 after the first order
REPEAT_WINDOW_DAYS = 180  # Olist 180-day repeat definition (from first order)
# Inflow months: first-purchase months whose day-30 eligibility can be
# observed before the data ends (31 Aug 2018): Jan 2017 to Jul 2018.
INFLOW_FIRST_MONTH, INFLOW_LAST_MONTH = "2017-01", "2018-07"
RECENT_MONTHS = 6


def read_only_checks(conn) -> dict:
    """Reproduce headline Olist numbers, to prove we use the same definitions."""
    q_overall = """SELECT COUNT(*) AS n, AVG(is_repeat_180d::int) AS rate
                   FROM analysis.v_customers WHERE eligible_180d"""
    q_segment = """SELECT COUNT(*) FROM analysis.v_customer_rfm
                   WHERE segment = 'Promising high-value one-timers'"""
    q_threshold = """SELECT MIN(monetary) FILTER (WHERE m_score >= 4) AS min_m4,
                            MAX(monetary) FILTER (WHERE m_score = 3)  AS max_m3
                     FROM analysis.v_customer_rfm"""
    overall = conn.execute(text(q_overall)).mappings().one()
    thr = conn.execute(text(q_threshold)).mappings().one()
    return {
        "read_only_session": conn.execute(text("SHOW transaction_read_only")).scalar(),
        "all_customers_180d_n": int(overall["n"]),
        "all_customers_180d_repeat_rate": float(overall["rate"]),
        "promising_segment_size": int(conn.execute(text(q_segment)).scalar()),
        "high_value_threshold": float(thr["min_m4"]),
        "highest_value_with_m_score_3": float(thr["max_m3"]),
    }


def read_named_queries() -> dict:
    """Split the .sql file into its '-- name: xxx' blocks."""
    text_sql = (SQL_DIR / "olist_eligible_customers.sql").read_text(encoding="utf-8")
    queries = {}
    for block in text_sql.split("-- name: ")[1:]:
        name, _, body = block.partition("\n")
        queries[name.strip()] = body.strip().rstrip(";")
    return queries


def load_customers(conn) -> pd.DataFrame:
    q = read_named_queries()
    customers = pd.read_sql(text(q["customers"]), conn)
    orders = pd.read_sql(text(q["orders"]), conn)

    # First-day product value: orders on the customer's first purchase date
    orders["product_value"] = orders["product_value"].astype(float)
    merged = orders.merge(customers[["customer_unique_id", "first_purchase_date"]],
                          on="customer_unique_id")
    first_day = (merged[merged["purchase_date"] == merged["first_purchase_date"]]
                 .groupby("customer_unique_id")["product_value"].sum()
                 .rename("first_day_value"))

    df = customers.merge(first_day, on="customer_unique_id", how="left")
    if df["first_day_value"].isna().any():
        raise ValueError("Some customers have no first-day orders; check the join.")
    df["first_purchase_date"] = pd.to_datetime(df["first_purchase_date"])
    return df


def flag_eligible(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    df = df.copy()
    df["high_value_first_day"] = df["first_day_value"] >= threshold
    repeated_by_contact = df["days_to_second"].notna() & (df["days_to_second"] <= CONTACT_DAY)
    df["eligible_at_contact"] = df["high_value_first_day"] & ~repeated_by_contact
    df["repeat_180d"] = df["days_to_second"].notna() & (df["days_to_second"] <= REPEAT_WINDOW_DAYS)
    return df


def baseline(df: pd.DataFrame) -> dict:
    cohort = df[df["eligible_180d"]]
    hv = cohort[cohort["high_value_first_day"]]
    elig = cohort[cohort["eligible_at_contact"]]
    return {
        "cohort_customers_180d": len(cohort),
        "high_value_first_day_customers": len(hv),
        "high_value_repeat_rate_180d_no_day30_filter": hv["repeat_180d"].mean(),
        "high_value_repeated_by_day30": int((hv["repeat_180d"] & ~hv["eligible_at_contact"]).sum()),
        "eligible_customers": len(elig),
        "eligible_repeaters_day31_to_180": int(elig["repeat_180d"].sum()),
        "eligible_repeat_rate_180d": elig["repeat_180d"].mean(),
    }


def monthly_inflow(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = df.assign(first_month=df["first_purchase_date"].dt.strftime("%Y-%m"))
    window = df[(df["first_month"] >= INFLOW_FIRST_MONTH) & (df["first_month"] <= INFLOW_LAST_MONTH)]
    monthly = (window[window["eligible_at_contact"]]
               .groupby("first_month").size().rename("newly_eligible").reset_index())
    recent = monthly.tail(RECENT_MONTHS)["newly_eligible"]
    return monthly, {
        "months": f"{INFLOW_FIRST_MONTH} to {INFLOW_LAST_MONTH}",
        "n_months": len(monthly),
        "mean_per_month_all": monthly["newly_eligible"].mean(),
        "mean_per_month_recent": recent.mean(),
        "recent_months": f"last {RECENT_MONTHS} months ({monthly['first_month'].iloc[-RECENT_MONTHS]} to {INFLOW_LAST_MONTH})",
        "min_month": int(monthly["newly_eligible"].min()),
        "max_month": int(monthly["newly_eligible"].max()),
    }


def median_repeat_order_value() -> dict:
    """Read (read-only) the median repeat-order value the Olist memo used."""
    row = pd.read_csv(OLIST_IMPACT_CSV).iloc[0]
    return {
        "value_brl": float(row["median_second_visit_value"]),
        "n_second_visits": int(row["n_second_visits"]),
        "source": "Olist project outputs/phase4/q09_05_impact_second_purchase_campaign.csv",
        "note": ("Median second-visit product value of all 180-day repeaters (not specific to "
                 "high-value customers); product revenue only, no freight or margin."),
    }


def main() -> None:
    engine = get_olist_readonly_engine()
    with engine.connect() as conn:
        checks = read_only_checks(conn)
        df = load_customers(conn)

    df = flag_eligible(df, checks["high_value_threshold"])
    base = baseline(df)
    monthly, inflow = monthly_inflow(df)

    out = to_builtin({"checks": checks, "baseline": base, "inflow": inflow,
                      "median_repeat_order_value": median_repeat_order_value(),
                      "definitions": {"contact_day": CONTACT_DAY,
                                      "repeat_window_days_from_first_order": REPEAT_WINDOW_DAYS,
                                      "cohort": "first purchase 2017-01-01 to 2018-03-04 (Olist eligible_180d)"}})
    OUTPUTS_DIR.mkdir(exist_ok=True)
    (OUTPUTS_DIR / "olist_baseline.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    monthly.to_csv(OUTPUTS_DIR / "olist_monthly_inflow.csv", index=False)

    print(json.dumps(out, indent=2))
    print(monthly.to_string(index=False))


if __name__ == "__main__":
    main()
