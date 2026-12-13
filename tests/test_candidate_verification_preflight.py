import importlib.util
import runpy
from pathlib import Path

import pytest


def test_missing_yfinance_fails_with_install_instruction_before_budget_reservation(monkeypatch):
    namespace = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "run_universe_verification_queue.py"))
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None if name == "yfinance" else importlib.util.find_spec(name))
    with pytest.raises(RuntimeError, match="No monthly run has been reserved"):
        namespace["require_yfinance"]()


def test_installed_yfinance_passes_dependency_preflight(monkeypatch):
    namespace = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "run_universe_verification_queue.py"))
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object() if name == "yfinance" else importlib.util.find_spec(name))
    namespace["require_yfinance"]()


def test_dependency_failure_is_released_for_retry_without_provider_cooldown():
    import pandas as pd
    namespace = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "run_universe_verification_queue.py"))
    registry = pd.DataFrame([{
        "yahoo_ticker": "ABC.NS",
        "last_message": "No module named 'yfinance'",
        "next_check_at_utc": "2099-01-01T00:00:00+00:00",
        "failure_streak": "1",
    }])
    recovered = namespace["release_dependency_blocked_candidates"](registry)
    assert recovered.loc[0, "failure_streak"] == "0"
    assert recovered.loc[0, "next_check_at_utc"] != "2099-01-01T00:00:00+00:00"
    assert registry.loc[0, "next_check_at_utc"] == "2099-01-01T00:00:00+00:00"
