"""Load data/raw/hillstrom.csv into the PostgreSQL table 'hillstrom'.

Run from the project folder (after download_data.py):
    python src/load_to_postgres.py

The table is created by sql/01_create_table.sql with explicit types and
CHECK rules, so PostgreSQL itself rejects bad values (e.g. visit = 2).
"""

import sys

import pandas as pd
from sqlalchemy import text

from config import EXPECTED_ROWS, RAW_CSV, SQL_DIR, TABLE_NAME
from db import get_engine


def read_csv_with_id() -> pd.DataFrame:
    if not RAW_CSV.exists():
        sys.exit(f"{RAW_CSV} not found. Run: python src/download_data.py")

    df = pd.read_csv(RAW_CSV)
    # customer_id = position in the CSV (1..64,000), so it is identical
    # every time we reload and can be used to cross-check rows later
    df.insert(0, "customer_id", range(1, len(df) + 1))
    return df


def create_table(engine) -> None:
    ddl = (SQL_DIR / "01_create_table.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:  # begin() commits automatically at the end
        conn.exec_driver_sql(ddl)


def insert_rows(engine, df: pd.DataFrame) -> None:
    # if_exists="append" keeps the types from our CREATE TABLE
    # instead of letting pandas guess them
    df.to_sql(TABLE_NAME, engine, if_exists="append", index=False,
              chunksize=5_000, method="multi")


def check_row_count(engine, csv_rows: int) -> None:
    with engine.connect() as conn:
        db_rows = conn.execute(text(f"SELECT COUNT(*) FROM {TABLE_NAME}")).scalar()
    print(f"Rows in CSV: {csv_rows:,} | rows in PostgreSQL: {db_rows:,}")
    if db_rows != csv_rows or db_rows != EXPECTED_ROWS:
        sys.exit("Row counts do not match. Something went wrong in the load.")
    print("Load check passed.")


def main() -> None:
    df = read_csv_with_id()
    engine = get_engine()
    create_table(engine)
    insert_rows(engine, df)
    check_row_count(engine, len(df))


if __name__ == "__main__":
    main()
