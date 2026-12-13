from datetime import date

import pandas as pd

from nse_equity_research.common.historical_reliability import (
    audit_history_directory,
    audit_history_frame,
)


def sample_history():
    idx = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"])
    return pd.DataFrame({
        "Open": [100, 101, 102, 103],
        "High": [102, 103, 104, 105],
        "Low": [99, 100, 101, 102],
        "Close": [101, 102, 103, 104],
        "Adj Close": [99, 100, 101, 102],
        "Volume": [1000, 1100, 1200, 1300],
        "Dividends": [0, 0, 1.5, 0],
        "Stock Splits": [0, 0, 0, 2],
    }, index=idx)


def test_clean_history_passes_and_reports_actions_and_adjustment():
    result = audit_history_frame(sample_history(), "TEST.NS", as_of=date(2025, 1, 7))
    assert result["status"] == "PASS"
    assert result["adjusted_series_available"] is True
    assert result["dividend_rows"] == 1
    assert result["split_rows"] == 1
    assert result["corporate_action_rows"] == 2


def test_calendar_gap_is_review_flag_not_hard_failure():
    frame = sample_history()
    frame.index = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-10", "2025-01-13"])
    result = audit_history_frame(frame, "TEST.NS", as_of=date(2025, 1, 13))
    assert result["potential_calendar_gaps"] == 1
    assert result["status"] == "REVIEW_REQUIRED"
    assert not result["hard_issues"]


def test_invalid_ohlc_blocks_history():
    frame = sample_history()
    frame.iloc[0, frame.columns.get_loc("High")] = 90
    result = audit_history_frame(frame, "TEST.NS", as_of=date(2025, 1, 7))
    assert result["status"] == "BLOCKED"
    assert "invalid_ohlc_relationship" in result["hard_issues"]


def test_stale_and_suspicious_moves_are_review_flags():
    frame = sample_history()
    frame.iloc[2, frame.columns.get_loc("Close")] = 180
    frame.iloc[2, frame.columns.get_loc("High")] = 181
    result = audit_history_frame(frame, "TEST.NS", as_of=date(2025, 1, 30))
    assert result["status"] == "REVIEW_REQUIRED"
    assert "latest_bar_stale" in result["review_flags"]
    assert "large_daily_price_moves_require_corporate_action_review" in result["review_flags"]


def test_empty_history_is_unusable():
    result = audit_history_frame(pd.DataFrame(), "EMPTY.NS", as_of=date(2025, 1, 1))
    assert result["status"] == "NO_DATA"
    assert result["hard_issues"] == ["history_empty"]


def test_directory_audit_handles_missing_directory(tmp_path):
    result = audit_history_directory(tmp_path / "not-created", as_of=date(2025, 1, 1))
    assert result.empty
