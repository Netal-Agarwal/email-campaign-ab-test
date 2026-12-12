"""Shared paths and constants, so every script points at the same files."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains src/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")  # so optional settings below can be overridden

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
REPORTS_DIR = PROJECT_ROOT / "reports"

RAW_CSV = RAW_DIR / "hillstrom.csv"
TABLE_NAME = "hillstrom"

# The columns the original dataset should have, in order
EXPECTED_COLUMNS = [
    "recency", "history_segment", "history", "mens", "womens",
    "zip_code", "newbie", "channel", "segment",
    "visit", "conversion", "spend",
]
EXPECTED_ROWS = 64_000

# Experiment groups (values of the 'segment' column)
CONTROL = "No E-Mail"
MENS = "Mens E-Mail"
WOMENS = "Womens E-Mail"
GROUPS = [MENS, WOMENS, CONTROL]

# The three comparisons we care about: (treatment, baseline)
COMPARISONS = [(MENS, CONTROL), (WOMENS, CONTROL), (MENS, WOMENS)]

# Pre-experiment customer attributes (set before the emails were sent)
NUMERIC_COVARIATES = ["recency", "history"]
BINARY_COVARIATES = ["mens", "womens", "newbie"]
CATEGORICAL_COVARIATES = ["zip_code", "channel", "history_segment"]

# --- Analysis conventions (chosen thresholds, NOT facts from the data) ---
# SRM alarm level: a strict cut-off is common because with big samples
# a real mismatch gives a tiny p-value, and we don't want false alarms.
SRM_ALPHA = 0.001
# |standardised mean difference| below 0.1 is a widely used rule of thumb
# for "groups are balanced on this attribute".
SMD_THRESHOLD = 0.1
# Significance level for the main tests (judged on Holm-adjusted p-values)
ALPHA = 0.05
# Bootstrap settings: fixed seed so results are identical on every run
N_BOOTSTRAP = 10_000
BOOTSTRAP_SEED = 42

# --- Business ASSUMPTIONS (not in the data; change them to suit) ---
# The dataset has no cost or margin information. These are placeholders
# so the ROI maths can be shown; every output labels them as assumed.
#
# Headline framing = break-even cost per email (depends only on the margin)
# plus ROI across COST_SENSITIVITY. The single cost below is a deliberately
# PESSIMISTIC stress test: typical bulk email costs are far lower.
ASSUMED_GROSS_MARGIN = 0.40          # share of revenue kept after cost of goods
STRESS_TEST_COST_PER_EMAIL = 0.10    # pessimistic dollars per email, stress test only
# Range of email costs for the ROI sensitivity table
COST_SENSITIVITY = [0.01, 0.05, 0.10, 0.25, 0.50]

# --- Phase 5: segments and targeting ---
# Segment dimension name -> column in the v_customers view
SEGMENT_DIMENSIONS = {
    "zip_code": "zip_code",
    "channel": "channel",
    "history_segment": "history_segment",
    "past_buyer_type": "past_buyer_type",
    "newbie": "newbie_label",
    "recency_bucket": "recency_bucket",
}
# A segment estimate is flagged unreliable if any arm has fewer conversions
# than this (rule of thumb, not a law of statistics)
MIN_CONVERSIONS_PER_ARM = 30
# Random 50/50 split: choose targets on one half, judge them on the other
SPLIT_SEED = 2008
N_BOOTSTRAP_POLICY = 1_000
POLICY_BOOTSTRAP_SEED = 7

# --- Phase 6: designing an Olist second-purchase test ---
# Baselines and inflow are NOT typed here: they are read from
# outputs/olist_baseline.json (computed by src/olist_baseline.py).
DESIGN_POWER = 0.80                       # chance of detecting the MDE if it is real
DESIGN_MDES_PP = [0.005, 0.01, 0.02, 0.05]  # absolute uplifts: +0.5, +1, +2, +5 points
# Campaign share of enrolled customers (the rest is the hold-out)
DESIGN_SPLITS = {"50/50": 0.50, "80/20": 0.80, "90/10": 0.90}
FOLLOW_UP_DAYS = 150          # day-30 contact to day 180 (window runs from first order)
DAYS_PER_MONTH = 365.25 / 12  # average month length, for converting days to months
FIXED_ENROLMENT_MONTHS = [6, 12]
# The design we recommend at the top of experiment_design.md
RECOMMENDED_SPLIT = "80/20"
RECOMMENDED_MDE_PP = 0.01
# ASSUMED share of product revenue Olist keeps (margin / commission). Not in
# the data; same placeholder as Phase 4, used only to show how the affordable
# offer cost drops once margin is applied.
OLIST_ASSUMED_MARGIN = 0.40
# Olist project folder (read-only), for the median repeat-order value that
# the Olist memo used. Override with OLIST_PROJECT_DIR in .env if it moves.
OLIST_PROJECT_DIR = Path(os.getenv("OLIST_PROJECT_DIR", "D:/Projects/olist-retention-analysis"))
OLIST_IMPACT_CSV = OLIST_PROJECT_DIR / "outputs" / "phase4" / "q09_05_impact_second_purchase_campaign.csv"

# --- Phase 7: AI memo ---
# Provider and model names can be overridden in .env. Defaults checked against
# the Gemini and Groq model docs in Dec 2026: gemini-3.8-flash is badged Stable
# with no deprecation date (and wrote clearer memos than gemini-3.5-flash-lite,
# also Stable, which is a good cheaper fallback); openai/gpt-oss-120b is a Groq
# production model with self-serve pricing.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
# Facts about the dataset that are not computed results but may appear in the
# memo (documented in the dataset description, not invented)
MEMO_CONTEXT_FACTS = {
    "dataset_year": 2008,          # MineThatData E-Mail Analytics Challenge
    "tracking_period_weeks": 2,    # outcomes tracked for two weeks after the email
    "per_n_emails": 1000,          # money is reported "per 1,000 emails"
    "confidence_level_pct": 95,    # every interval in this project is a 95% interval
}
