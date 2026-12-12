"""Rebuild the whole project with one command, from the project folder:

    python run_all.py

Before the first run: install requirements.txt, create an empty PostgreSQL
database and fill in .env (see the README).

Steps run in order and stop at the first failure. Two steps are optional and
are skipped with a message when their inputs are missing:
  - Olist test design: needs the database and folder of my earlier Olist project
  - AI memo: needs an API key in .env
When a step is skipped, its saved outputs in the repo are left as they are.

Options:
    --force-download   fetch the raw CSV again even if it is already there
    --skip-memo        keep the saved AI memo, even if an API key is set
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import text  # noqa: E402

from config import LLM_PROVIDER, OLIST_IMPACT_CSV, RAW_CSV  # noqa: E402
from db import get_engine, get_olist_readonly_engine  # noqa: E402

API_KEY_NAMES = {"gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY"}


# ---------- Can this step run? Each check returns a reason to skip, or None ----------

def short(err: Exception) -> str:
    """First line of an error: enough to see what is wrong."""
    return str(err).strip().splitlines()[0] if str(err).strip() else type(err).__name__


def database_problem() -> str | None:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as err:
        return short(err)
    return None


def why_skip_download(force: bool) -> str | None:
    if RAW_CSV.exists() and not force:
        return f"{RAW_CSV.name} is already in data/raw (use --force-download to fetch it again)"
    return None


def why_skip_olist() -> str | None:
    if not os.getenv("OLIST_DB_NAME"):
        return "OLIST_DB_NAME is not set in .env"
    if not OLIST_IMPACT_CSV.exists():
        return f"Olist project file not found: {OLIST_IMPACT_CSV}"
    try:
        with get_olist_readonly_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM analysis.v_customers LIMIT 1"))
    except Exception as err:
        return f"Olist database is not available ({short(err)})"
    return None


def why_skip_memo(skip_requested: bool) -> str | None:
    if skip_requested:
        return "--skip-memo was used"
    key_name = API_KEY_NAMES.get(LLM_PROVIDER)
    if key_name and not os.getenv(key_name):
        return f"{key_name} is not set in .env"
    return None


# ---------- Running ----------

def run_step(name: str, command: list[str], skip_reason: str | None = None) -> str:
    print(f"\n=== {name} ===", flush=True)
    if skip_reason:
        print(f"SKIPPED: {skip_reason}. Saved files are left unchanged.", flush=True)
        return "skipped"
    start = time.time()
    # Same Python as this script, so the active virtual environment is used
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, *command], cwd=ROOT, env=env)
    if result.returncode != 0:
        sys.exit(f"\nSTOPPED: '{name}' failed (see the message above). Later steps were not run.")
    return f"done in {time.time() - start:.0f}s"


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild every output in order.")
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--skip-memo", action="store_true")
    args = parser.parse_args()

    problem = database_problem()  # checked first: almost every step needs it
    if problem:
        sys.exit(f"Cannot connect to PostgreSQL: {problem}\n"
                 "Check that PostgreSQL is running, that .env is filled in (copy .env.example), and that "
                 "the database in DB_NAME exists, e.g. CREATE DATABASE email_ab_test;")

    olist_skip = why_skip_olist()
    steps = [
        ("Download data", ["src/download_data.py"], why_skip_download(args.force_download)),
        ("Load into PostgreSQL", ["src/load_to_postgres.py"], None),
        ("Data profile", ["src/profile_data.py"], None),
        ("SQL views and metrics", ["src/run_sql_metrics.py"], None),
        ("Sanity checks", ["src/sanity_checks.py"], None),
        ("A/B tests and economics", ["src/run_ab_tests.py"], None),
        ("Segments and targeting", ["src/run_segments.py"], None),
        ("Olist baseline (read-only)", ["src/olist_baseline.py"], olist_skip),
        ("Olist test design", ["src/run_experiment_design.py"], olist_skip),
        ("README and business memo", ["src/build_docs.py"], None),
        ("AI memo", ["src/generate_memo.py"], why_skip_memo(args.skip_memo)),
        ("Unit tests", ["-m", "pytest", "-q"], None),
    ]
    summary = [(name, run_step(name, command, skip)) for name, command, skip in steps]

    print("\n=== Summary ===")
    for name, status in summary:
        print(f"  {name:<28} {status}")
    if dict(summary)["AI memo"] != "skipped":
        print("\nThe AI memo was written again. Read reports/ai_memo.md before you share it: "
              "the validator checks its numbers, not its meaning.")


if __name__ == "__main__":
    main()
