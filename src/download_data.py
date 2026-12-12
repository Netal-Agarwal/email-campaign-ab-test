"""Download the Hillstrom MineThatData e-mail dataset into data/raw/.

Run from the project folder:
    python src/download_data.py

It tries the official MineThatData file first. If that is unavailable,
it falls back to scikit-uplift's copy (pip install scikit-uplift).
Either way, the file is checked before we trust it.
"""

import io
import sys

import pandas as pd
import requests

from config import EXPECTED_COLUMNS, EXPECTED_ROWS, RAW_CSV, RAW_DIR

OFFICIAL_URL = (
    "http://www.minethatdata.com/"
    "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
)


def download_official() -> pd.DataFrame:
    """Fetch the CSV from Kevin Hillstrom's site."""
    print(f"Trying official source:\n  {OFFICIAL_URL}")
    response = requests.get(OFFICIAL_URL, timeout=60)
    response.raise_for_status()  # turns a 404 / 500 into an error
    return pd.read_csv(io.StringIO(response.text))


def download_from_sklift() -> pd.DataFrame:
    """Fallback: scikit-uplift ships a copy of the same dataset."""
    print("Trying fallback: scikit-uplift fetch_hillstrom")
    from sklift.datasets import fetch_hillstrom  # imported here: optional package

    bunch = fetch_hillstrom(target_col="all")
    # sklift splits the file into features, outcomes and the group column;
    # glue them back together into the original layout
    df = pd.concat([bunch.data, bunch.target], axis=1)
    df["segment"] = bunch.treatment
    return df[EXPECTED_COLUMNS]


def validate(df: pd.DataFrame) -> None:
    """Stop early if the file is not what we expect."""
    if list(df.columns) != EXPECTED_COLUMNS:
        raise ValueError(f"Unexpected columns: {list(df.columns)}")
    if len(df) != EXPECTED_ROWS:
        raise ValueError(f"Expected {EXPECTED_ROWS} rows, got {len(df)}")
    print(f"Check passed: {len(df):,} rows, {len(df.columns)} columns.")


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    try:
        df = download_official()
    except Exception as err:
        print(f"Official download failed: {err}")
        try:
            df = download_from_sklift()
        except ImportError:
            sys.exit("Fallback needs scikit-uplift: pip install scikit-uplift")

    validate(df)
    df.to_csv(RAW_CSV, index=False)
    print(f"Saved to {RAW_CSV}")


if __name__ == "__main__":
    main()
