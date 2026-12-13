from datetime import date

import pandas as pd
import pytest

from nse_equity_research.common.ingestion import (
    IngestionConfig,
    fetch_with_retry,
    merge_incremental_history,
    normalize_yahoo_history,
    run_market_data_ingestion,
    validate_ohlcv_integrity,
)


def yahoo_frame(dates, closes):
    return pd.DataFrame({
        "Open": closes, "High": [v + 1 for v in closes],
        "Low": [v - 1 for v in closes], "Close": closes,
        "Adj Close": closes, "Volume": [1000] * len(closes),
        "Dividends": [0.0] * len(closes), "Stock Splits": [0.0] * len(closes),
    }, index=pd.to_datetime(dates))


def test_normalize_yahoo_history_has_stable_columns():
    result = normalize_yahoo_history("test.ns", yahoo_frame(["2026-01-01"], [100.0]))
    assert result.loc[0, "yahoo_ticker"] == "TEST.NS"
    assert result.loc[0, "trade_date"] == date(2026, 1, 1)
    assert "Adj Close" in result.columns
    assert "retrieved_at_utc" in result.columns


def test_normalize_handles_missing_adjusted_close_and_actions():
    frame = yahoo_frame(["2026-01-01"], [100.0]).drop(columns=["Adj Close", "Dividends", "Stock Splits"])
    result = normalize_yahoo_history("TEST.NS", frame)
    assert result.loc[0, "Adj Close"] == 100.0
    assert result.loc[0, "Dividends"] == 0.0
    assert result.loc[0, "Stock Splits"] == 0.0


def test_retry_recovers_after_transient_exception():
    calls = {"n": 0}
    def fetcher(ticker, since):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("temporary")
        return yahoo_frame(["2026-01-01"], [100.0])
    sleeps = []
    result, attempts = fetch_with_retry("TEST.NS", fetcher, IngestionConfig(max_attempts=3), sleeps.append, lambda: 0)
    assert attempts == 2
    assert not result.empty
    assert sleeps == [2.0]


def test_retry_passes_incremental_start_date_to_fetcher():
    seen = []
    since = date(2026, 1, 2)
    def fetcher(ticker, requested_since):
        seen.append(requested_since)
        return pd.DataFrame()
    fetch_with_retry("TEST.NS", fetcher, IngestionConfig(max_attempts=3),
                     sleeper=lambda _: None, since=since)
    assert seen == [since]


def test_retry_fails_after_max_attempts():
    def fetcher(ticker, since):
        raise ConnectionError("offline")
    with pytest.raises(RuntimeError, match="after 2 attempts"):
        fetch_with_retry("TEST.NS", fetcher, IngestionConfig(max_attempts=2), lambda _: None, lambda: 0)


def test_merge_prefers_newer_retrieval_for_duplicate_date():
    old = normalize_yahoo_history("TEST.NS", yahoo_frame(["2026-01-01"], [100.0]))
    new = normalize_yahoo_history("TEST.NS", yahoo_frame(["2026-01-01", "2026-01-02"], [101.0, 102.0]))
    merged = merge_incremental_history(old, new)
    assert len(merged) == 2
    assert merged.loc[merged.trade_date == date(2026, 1, 1), "Close"].iloc[0] == 101.0


def test_pipeline_writes_parquet_and_report_without_duckdb(tmp_path, monkeypatch):
    # Isolate persistence: parquet path is exercised; DuckDB write is mocked.
    import nse_equity_research.common.ingestion as module
    monkeypatch.setattr(module, "_persist_duckdb", lambda *args, **kwargs: None)
    def fake_to_parquet(self, path, index=False):
        with open(path, "wb") as file:
            file.write(b"parquet-test")

    monkeypatch.setattr(pd.DataFrame, "to_parquet", fake_to_parquet)
    monkeypatch.setattr(module, "_read_existing", lambda path: pd.DataFrame())
    summary = run_market_data_ingestion(
        ["TEST.NS"], tmp_path / "historical" / "market", tmp_path / "research.duckdb",
        IngestionConfig(request_pause_seconds=0),
        fetcher=lambda ticker, since: yahoo_frame(["2026-01-01"], [100.0]),
        sleeper=lambda _: None,
    )
    assert summary["successful"] == 1
    assert summary["rows_received"] == 1
    assert list((tmp_path / "historical" / "market").glob("*.parquet"))
    assert list((tmp_path / "historical" / "reports").glob("market_ingestion_*.json"))


def test_backoff_jitter_never_exceeds_configured_cap():
    calls = {"n": 0}
    def fetcher(ticker, since):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("temporary")
        return yahoo_frame(["2026-01-01"], [100.0])
    sleeps = []
    fetch_with_retry("TEST.NS", fetcher,
                     IngestionConfig(max_attempts=3, backoff_seconds=10, max_backoff_seconds=12),
                     sleeper=sleeps.append, random_fn=lambda: 1.0)
    assert sleeps == [11.0, 12.0]


def test_retry_after_is_respected_but_capped():
    calls = {"n": 0}
    class RateLimitError(Exception):
        retry_after = 90
    def fetcher(ticker, since):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RateLimitError("rate limited")
        return yahoo_frame(["2026-01-01"], [100.0])
    sleeps = []
    fetch_with_retry("TEST.NS", fetcher,
                     IngestionConfig(max_attempts=2, backoff_seconds=2, max_backoff_seconds=15),
                     sleeper=sleeps.append, random_fn=lambda: 0)
    assert sleeps == [15.0]


def test_ohlcv_integrity_detects_invalid_relationship_and_negative_volume():
    frame = yahoo_frame(["2026-01-01"], [100.0])
    frame.loc[frame.index[0], "High"] = 90.0
    frame.loc[frame.index[0], "Volume"] = -1
    assert validate_ohlcv_integrity(normalize_yahoo_history("TEST.NS", frame)) == [
        "negative_volume", "invalid_ohlc_relationship"
    ]


def test_ohlcv_integrity_does_not_impute_missing_values():
    frame = yahoo_frame(["2026-01-01"], [100.0])
    frame.loc[frame.index[0], "Open"] = float("nan")
    normalized = normalize_yahoo_history("TEST.NS", frame)
    assert validate_ohlcv_integrity(normalized) == []
    assert pd.isna(normalized.loc[0, "Open"])
