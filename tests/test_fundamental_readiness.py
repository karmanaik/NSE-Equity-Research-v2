from nse_equity_research.fundamental.readiness import audit_fundamental_backtest_readiness


def test_yahoo_style_retrieval_only_snapshots_are_blocked():
    snapshots = [{"ticker": "ABC.NS", "retrieved_at_utc": "2026-01-01T00:00:00Z"}]
    result = audit_fundamental_backtest_readiness(snapshots)
    assert result["status"] == "BLOCKED_POINT_IN_TIME_DATA"
    assert result["ticker_audit"][0]["missing_availability_time"] == 1


def test_valid_availability_timestamps_pass_minimum_history_gate():
    snapshots = [
        {"ticker": "ABC.NS", "retrieved_at_utc": f"{year}-{month:02d}-10T00:00:00Z",
         "fundamentals_available_at_utc": f"{year}-{month:02d}-01T00:00:00Z"}
        for year, month in ((2025, 1), (2025, 4), (2025, 7), (2025, 10), (2026, 1))
    ]
    result = audit_fundamental_backtest_readiness(
        snapshots, minimum_months=5, minimum_span_days=365
    )
    assert result["status"] == "ELIGIBLE_FOR_FURTHER_REVIEW"
    assert result["eligible_tickers"] == ["ABC.NS"]


def test_availability_after_retrieval_is_rejected():
    snapshots = [{"ticker": "ABC.NS", "retrieved_at_utc": "2026-01-01T00:00:00Z",
                  "available_at_utc": "2026-01-02T00:00:00Z"}]
    result = audit_fundamental_backtest_readiness(snapshots)
    assert result["status"] == "BLOCKED_POINT_IN_TIME_DATA"
    assert result["ticker_audit"][0]["invalid_availability_retrieval_order"] == 1


def test_empty_fundamental_snapshot_collection_is_blocked():
    assert audit_fundamental_backtest_readiness([])["status"] == "BLOCKED_NO_ARCHIVED_SNAPSHOTS"
