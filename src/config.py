"""Shared paths and constants, so every script points at the same files."""

from pathlib import Path

# Project root = the folder that contains src/
PROJECT_ROOT = Path(__file__).resolve().parent.parent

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
