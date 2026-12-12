"""Phase 3: build the SQL metric views and export them to outputs/.

Run from the project folder:
    python src/run_sql_metrics.py

Steps:
1. Run sql/02_metrics_views.sql (creates the views).
2. Check the data is logically consistent (e.g. nobody spent without converting).
3. Read the views and cross-check the headline numbers against pandas,
   so a mistake in the SQL would be caught.
4. Save outputs/group_metrics.csv and outputs/segment_metrics.csv.
"""

import sys

import numpy as np
import pandas as pd
from sqlalchemy import text

from config import GROUPS, OUTPUTS_DIR, SQL_DIR, TABLE_NAME
from db import get_engine

COUNT_COLS = ["customers", "visits", "conversions"]
METRIC_COLS = ["visit_rate", "conversion_rate", "total_revenue",
               "spend_per_customer", "spend_sd", "spend_per_converter"]

# Each query should return 0 if the data makes sense
CONSISTENCY_CHECKS = {
    "spend > 0 but no conversion": "SELECT COUNT(*) FROM hillstrom WHERE spend > 0 AND conversion = 0",
    "conversion but zero spend":   "SELECT COUNT(*) FROM hillstrom WHERE conversion = 1 AND spend = 0",
    "conversion without a visit":  "SELECT COUNT(*) FROM hillstrom WHERE conversion = 1 AND visit = 0",
}


def create_views(engine) -> None:
    sql = (SQL_DIR / "02_metrics_views.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)
    print("Views created: v_customers, v_group_metrics, v_segment_metrics")


def run_consistency_checks(engine) -> None:
    with engine.connect() as conn:
        for name, query in CONSISTENCY_CHECKS.items():
            bad_rows = conn.execute(text(query)).scalar()
            print(f"  {name}: {bad_rows} rows")
            if bad_rows:
                sys.exit("Data consistency check failed, stopping.")
    print("Consistency checks passed.")


def read_view(engine, view: str) -> pd.DataFrame:
    df = pd.read_sql(f"SELECT * FROM {view}", engine)
    # PostgreSQL NUMERIC arrives as Python Decimal; convert to float for maths
    df[COUNT_COLS] = df[COUNT_COLS].astype(int)
    df[METRIC_COLS] = df[METRIC_COLS].astype(float)
    # Fixed group order (Mens, Womens, No E-Mail) for every output
    df["experiment_group"] = pd.Categorical(df["experiment_group"], GROUPS, ordered=True)
    return df


def cross_check_with_pandas(engine, group_metrics: pd.DataFrame) -> None:
    """Recompute the headline numbers in pandas; they must match the SQL."""
    raw = pd.read_sql(f"SELECT segment, visit, conversion, spend FROM {TABLE_NAME}", engine)
    raw["spend"] = raw["spend"].astype(float)
    expected = raw.groupby("segment").agg(
        customers=("visit", "size"),
        visit_rate=("visit", "mean"),
        conversion_rate=("conversion", "mean"),
        total_revenue=("spend", "sum"),
        spend_per_customer=("spend", "mean"),
    ).reindex(GROUPS)

    from_sql = group_metrics.set_index("experiment_group").loc[GROUPS, expected.columns]
    if not np.allclose(from_sql.values, expected.values):
        print(from_sql, expected, sep="\n")
        sys.exit("SQL and pandas disagree, check the views.")
    print("Cross-check passed: SQL and pandas give the same headline metrics.")


def main() -> None:
    engine = get_engine()
    create_views(engine)
    run_consistency_checks(engine)

    group_metrics = read_view(engine, "v_group_metrics").sort_values("experiment_group")
    segment_metrics = read_view(engine, "v_segment_metrics").sort_values(
        ["dimension", "level", "experiment_group"])
    cross_check_with_pandas(engine, group_metrics)

    OUTPUTS_DIR.mkdir(exist_ok=True)
    group_metrics.to_csv(OUTPUTS_DIR / "group_metrics.csv", index=False)
    segment_metrics.to_csv(OUTPUTS_DIR / "segment_metrics.csv", index=False)

    pd.set_option("display.width", 140)
    print("\nPer-group metrics:")
    print(group_metrics.to_string(index=False, float_format=lambda x: f"{x:,.4f}"))
    print(f"\nSegment rows: {len(segment_metrics)} "
          f"({segment_metrics['dimension'].nunique()} dimensions)")
    print(f"Saved group_metrics.csv and segment_metrics.csv to {OUTPUTS_DIR}")


if __name__ == "__main__":
    main()
