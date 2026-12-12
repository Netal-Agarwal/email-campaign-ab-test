"""run_all.py must skip the optional steps clearly, not crash on them."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run_all  # noqa: E402


def test_memo_skipped_without_key(monkeypatch):
    monkeypatch.setattr(run_all, "LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert "GEMINI_API_KEY" in run_all.why_skip_memo(False)


def test_memo_runs_with_key_unless_asked_to_skip(monkeypatch):
    monkeypatch.setattr(run_all, "LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    assert run_all.why_skip_memo(False) is None
    assert "--skip-memo" in run_all.why_skip_memo(True)


def test_olist_skipped_without_database_name(monkeypatch):
    monkeypatch.delenv("OLIST_DB_NAME", raising=False)
    assert "OLIST_DB_NAME" in run_all.why_skip_olist()


def test_olist_skipped_without_project_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("OLIST_DB_NAME", "olist")
    monkeypatch.setattr(run_all, "OLIST_IMPACT_CSV", tmp_path / "missing.csv")
    assert "not found" in run_all.why_skip_olist()


def test_skipped_step_runs_nothing_and_failed_step_stops(capsys):
    assert run_all.run_step("x", ["-c", "raise SystemExit(1)"], "no key") == "skipped"
    assert "SKIPPED: no key" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="'y' failed"):
        run_all.run_step("y", ["-c", "raise SystemExit(1)"])
