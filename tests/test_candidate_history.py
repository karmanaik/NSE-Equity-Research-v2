import pandas as pd
import pytest

from nse_equity_research.common.candidate_history import ingest_candidate_history


def sample_history(start="2025-01-01", periods=5):
    index = pd.date_range(start, periods=periods, freq="B", tz="Asia/Kolkata")
    return pd.DataFrame({
        "Open": [100.0] * periods,
        "High": [102.0] * periods,
        "Low": [99.0] * periods,
        "Close": [101.0] * periods,
        "Adj Close": [101.0] * periods,
        "Volume": [10000] * periods,
        "Dividends": [0.0] * periods,
        "Stock Splits": [0.0] * periods,
    }, index=index)


def read_pickle(path):
    return pd.read_pickle(path)


def write_pickle(frame, path):
    frame.to_pickle(path)


def test_candidate_history_is_saved_as_parquet_without_database_or_active_promotion(tmp_path):
    result = ingest_candidate_history(
        "ABC.NS", tmp_path, fetcher=lambda ticker, period: sample_history(),
        read_frame_fn=read_pickle, write_frame_fn=write_pickle,
    )
    saved = pd.read_pickle(tmp_path / "ABC.NS.parquet")
    assert result["status"] == "success"
    assert result["rows_written"] == 5
    assert saved["yahoo_ticker"].eq("ABC.NS").all()
    assert result["active_universe_modified"] is False
    assert result["duckdb_modified"] is False


def test_candidate_history_merges_and_deduplicates_retrieved_rows(tmp_path):
    ingest_candidate_history(
        "ABC.NS", tmp_path, fetcher=lambda ticker, period: sample_history(),
        read_frame_fn=read_pickle, write_frame_fn=write_pickle,
    )
    second = sample_history(start="2025-01-03", periods=5)
    result = ingest_candidate_history(
        "ABC.NS", tmp_path, fetcher=lambda ticker, period: second,
        read_frame_fn=read_pickle, write_frame_fn=write_pickle,
    )
    saved = pd.read_pickle(tmp_path / "ABC.NS.parquet")
    assert result["rows_written"] == 7
    assert not saved["trade_date"].duplicated().any()


def test_candidate_history_rejects_non_nse_suffix(tmp_path):
    with pytest.raises(ValueError, match="only .NS tickers"):
        ingest_candidate_history("ABC.BO", tmp_path, fetcher=lambda ticker, period: sample_history())


def test_empty_yahoo_history_is_not_persisted(tmp_path):
    result = ingest_candidate_history("EMPTY.NS", tmp_path, fetcher=lambda ticker, period: pd.DataFrame())
    assert result["status"] == "empty"
    assert not (tmp_path / "EMPTY.NS.parquet").exists()
