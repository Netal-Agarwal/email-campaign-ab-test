"""Tests for the memo number validator, the template fallback and the LLM client."""

import pytest

import llm_client
from generate_memo import template_memo
from memo_payload import build_payload
from memo_validator import extract_numbers, matches, style_warnings, validate_memo
from results_store import load_results

# A tiny made-up "results" and "payload" pair for unit tests
RESULTS = {"rate": 0.18283, "revenue": 769.8312, "loss": -241.827, "note": "Holm across 9 tests"}
PAYLOAD = {"context": {"year": 2008},
           "facts": {"Visit rate": "18.28%", "Revenue": "$769.83", "Gap": "-$241.83",
                     "Tests": "Holm across 9 tests"}}


# ---------- extraction ----------

def test_extracts_currency_commas_percent_and_points():
    found = extract_numbers("Revenue $1,053.70, visits 18.28% and a 7.66 percentage point gap.")
    assert [n["value"] for n in found] == [1053.70, 18.28, 7.66]
    assert [n["decimals"] for n in found] == [2, 2, 2]


def test_ignores_list_markers_and_model_names():
    found = extract_numbers("1. First point\n2) Second point using gemini-3.5 output")
    assert found == []


def test_reads_brazilian_real_and_unicode_minus():
    found = extract_numbers("R$89.90 and −$30.12")
    assert [n["value"] for n in found] == [89.90, 30.12]


# ---------- matching ----------

def test_rounding_tolerance():
    sources = {769.8312}
    assert matches(770, 0, sources)          # "$770" from 769.83
    assert matches(769.8, 1, sources)
    assert not matches(780, 0, sources)      # wrong number
    assert not matches(769.9, 1, sources)    # too far at 1 decimal


def test_x100_only_when_allowed():
    assert matches(18.28, 2, {0.18283}, allow_x100=True)
    assert not matches(18.28, 2, {0.18283}, allow_x100=False)


# ---------- full validation ----------

def test_good_memo_passes():
    memo = "Visits rose to 18.28%, revenue was about $770 and the gap was $241.83 across 9 tests (2008 data)."
    v = validate_memo(memo, PAYLOAD, RESULTS)
    assert v["status"] == "PASS"
    assert v["n_numbers_checked"] == 5


def test_invented_number_fails():
    v = validate_memo("Revenue was $800 per 1,000 emails.", PAYLOAD, RESULTS)
    assert v["status"] == "FAIL"
    assert {c["text"] for c in v["mismatches"]} == {"$800", "1,000"}


def test_payload_number_not_in_results_fails():
    bad_payload = {**PAYLOAD, "facts": {**PAYLOAD["facts"], "Made up": "$12.34"}}
    v = validate_memo("Visits rose to 18.28%.", bad_payload, RESULTS)
    assert v["status"] == "FAIL"
    assert [c["value"] for c in v["payload_mismatches"]] == [12.34]


def test_style_warnings():
    w = style_warnings("We will leverage this — and optimize the behavior.")
    assert any("em dash" in x for x in w)
    assert any("optimize" in x for x in w)
    assert any("behavior" in x for x in w)
    assert any("leverage" in x for x in w)


# ---------- template fallback and client ----------

def test_template_memo_passes_validation_on_real_results():
    results = load_results()
    payload = build_payload(results)
    v = validate_memo(template_memo(payload), payload, results)
    assert v["status"] == "PASS", v["mismatches"]
    assert v["style_warnings"] == []


def test_missing_key_raises_not_configured(monkeypatch):
    monkeypatch.setattr(llm_client, "LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm_client.LLMNotConfigured):
        llm_client.generate("system", "user")


def test_unknown_provider_rejected(monkeypatch):
    monkeypatch.setattr(llm_client, "LLM_PROVIDER", "nope")
    with pytest.raises(ValueError):
        llm_client.generate("system", "user")


def test_semantic_warnings():
    from memo_validator import semantic_warnings
    text = ("The email is profitable. At an assumed 40% margin it is profitable. "
            "This is proven. Avoid targeting by gender.")
    w = semantic_warnings(text)
    assert sum("'profitable' without" in x for x in w) == 1   # only the unconditional one
    assert any("proven" in x for x in w)
    assert any("gender" in x for x in w)
    assert semantic_warnings("Send the Mens email to everyone.") == []


def test_gender_disclaimer_is_not_flagged():
    from memo_validator import semantic_warnings
    assert semantic_warnings("Customer gender is not in the data.") == []
    assert semantic_warnings('"Mens" means the merchandise featured, not recipient gender.') == []
    assert len(semantic_warnings("We should segment customers by gender.")) == 1
