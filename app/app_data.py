"""Loading precomputed outputs and shared display settings for the app.

The app reads ONLY files in outputs/ and reports/. It never touches the
database and never calls an LLM, so it needs no secrets to run or deploy.
"""

import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
OUTPUTS = ROOT / "outputs"
REPORTS = ROOT / "reports"

# One colour per group, used in every tab (validated colour-blind-safe set)
GROUP_COLOURS = {"Mens E-Mail": "#257de0", "Womens E-Mail": "#f47230", "No E-Mail": "#00b894"}
GROUP_NAMES = {"Mens E-Mail": "Mens email", "Womens E-Mail": "Womens email", "No E-Mail": "No email"}
NEUTRAL = "#666666"


def display_label(text: str) -> str:
    """Display-only fixes. The source data spells 'Suburban' as 'Surburban';
    the data and outputs keep the original spelling."""
    return str(text).replace("Surburban", "Suburban")


def group_name(group: str) -> str:
    return GROUP_NAMES.get(group, group)


@st.cache_data
def load_results() -> dict:
    return json.loads((OUTPUTS / "results.json").read_text(encoding="utf-8"))


@st.cache_data
def load_json(name: str) -> dict:
    return json.loads((OUTPUTS / name).read_text(encoding="utf-8"))


@st.cache_data
def load_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(OUTPUTS / name)


@st.cache_data
def load_memo() -> str:
    text = (REPORTS / "ai_memo.md").read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.DOTALL)  # drop the generator comment
    # Drop the file's title line: the tab has its own heading. The memo body
    # is shown exactly as saved.
    return re.sub(r"\A# .*\n+", "", text)


@st.cache_data
def load_validation_report() -> str:
    return (REPORTS / "ai_memo_validation.md").read_text(encoding="utf-8")


def money(x: float, d: int = 2, cur: str = "$") -> str:
    return f"{'-' if x < 0 else ''}{cur}{abs(x):,.{d}f}"


def pct(x: float, d: int = 2) -> str:
    return f"{x:.{d}%}"
