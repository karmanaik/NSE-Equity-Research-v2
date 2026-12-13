from datetime import date

import pandas as pd

from nse_equity_research.technical.backtest_readiness import assess_backtest_readiness


def frame(rows=260):
    idx = pd.bdate_range("2025-01-01", periods=rows)
    close = pd.Series(range(100, 100 + rows), index=idx, dtype=float)
    return pd.DataFrame({
        "Open": close - 0.5, "High": close + 1, "Low": close - 1,
        "Close": close, "Adj Close": close * 0.98, "Volume": 10000,
        "Dividends": 0.0, "Stock Splits": 0.0,
    }, index=idx)


def test_clean_sufficient_history_is_ready():
    data = frame()
    result = assess_backtest_readiness(data, as_of=data.index[-1].date())
    assert result["status"] == "READY"
    assert result["hard_issues"] == []


def test_short_history_requires_review_not_block():
    data = frame(100)
    result = assess_backtest_readiness(data, as_of=data.index[-1].date())
    assert result["status"] == "REVIEW_REQUIRED"
    assert "insufficient_history_for_long_term_indicators" in result["review_flags"]


def test_duplicate_timestamps_block():
    data = frame()
    data.index = list(data.index[:-1]) + [data.index[-2]]
    result = assess_backtest_readiness(data, as_of=date(2026, 1, 1))
    assert result["status"] == "BLOCKED"
    assert "duplicate_price_timestamps" in result["hard_issues"]


def test_missing_adjustment_and_actions_are_review_flags():
    data = frame().drop(columns=["Adj Close", "Dividends", "Stock Splits"])
    result = assess_backtest_readiness(data, as_of=data.index[-1].date())
    assert result["status"] == "REVIEW_REQUIRED"
    assert "provider_adjusted_close_unavailable" in result["review_flags"]


def test_input_frame_is_not_modified():
    data = frame()
    before = data.copy(deep=True)
    assess_backtest_readiness(data, as_of=data.index[-1].date())
    pd.testing.assert_frame_equal(data, before)


def test_bias_disclosures_are_explicit():
    result = assess_backtest_readiness(frame(), as_of=frame().index[-1].date())
    assert any("survivorship bias" in item for item in result["bias_disclosures"])
