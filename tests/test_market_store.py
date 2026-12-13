from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from nse_equity_research.common.market_store import DuckDBMarketDataStore


def _price_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Open": [100.0, 102.0],
            "High": [105.0, 106.0],
            "Low": [99.0, 101.0],
            "Close": [103.0, 104.0],
            "Adj Close": [102.5, 103.5],
            "Volume": [1000, 1200],
            "Dividends": [0.0, 0.0],
            "Stock Splits": [0.0, 0.0],
        },
        index=pd.DatetimeIndex(["2026-12-10", "2026-12-11"], name="Date"),
    )


def test_market_store_initialises_required_tables(tmp_path: Path):
    database_path = tmp_path / "market.duckdb"
    DuckDBMarketDataStore(database_path)

    connection = duckdb.connect(str(database_path), read_only=True)
    try:
        tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
    finally:
        connection.close()

    assert {
        "daily_ohlcv",
        "market_data_ingestion_runs",
        "market_data_ingestion_events",
    } <= tables


def test_market_store_persists_prices_and_upserts_existing_dates(tmp_path: Path):
    database_path = tmp_path / "market.duckdb"
    store = DuckDBMarketDataStore(database_path)
    frame = _price_frame()

    assert store.persist_prices("TEST.NS", frame) == 2
    assert store.latest_trade_date("TEST.NS") == date(2026, 12, 11)

    updated = frame.copy()
    updated.loc[pd.Timestamp("2026-12-11"), "Close"] = 109.0
    assert store.persist_prices("TEST.NS", updated) == 2

    connection = duckdb.connect(str(database_path), read_only=True)
    try:
        count = connection.execute(
            "SELECT COUNT(*) FROM daily_ohlcv WHERE yahoo_ticker = ?", ["TEST.NS"]
        ).fetchone()[0]
        close, retrieved_at, provider = connection.execute(
            "SELECT close, retrieved_at, provider FROM daily_ohlcv "
            "WHERE yahoo_ticker = ? AND trade_date = ?",
            ["TEST.NS", date(2026, 12, 11)],
        ).fetchone()
    finally:
        connection.close()

    assert count == 2
    assert close == 109.0
    assert retrieved_at is not None
    assert provider == "yfinance"


def test_market_store_records_run_and_ticker_audit(tmp_path: Path):
    database_path = tmp_path / "market.duckdb"
    store = DuckDBMarketDataStore(database_path)
    started_at = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)
    completed_at = datetime(2026, 12, 13, 9, 5, tzinfo=UTC)

    store.start_run("run-001", started_at, 1)
    store.log_ticker(
        "run-001",
        "TEST.NS",
        started_at,
        completed_at,
        "success",
        2,
        {"rows": 2, "quality_status": "pass"},
    )
    store.finish_run(
        "run-001",
        completed_at,
        "success",
        {"tickers_succeeded": 1, "tickers_failed": 0},
    )

    connection = duckdb.connect(str(database_path), read_only=True)
    try:
        run = connection.execute(
            "SELECT status, ticker_count FROM market_data_ingestion_runs "
            "WHERE run_id = 'run-001'"
        ).fetchone()
        event = connection.execute(
            "SELECT yahoo_ticker, status, records_persisted "
            "FROM market_data_ingestion_events WHERE run_id = 'run-001'"
        ).fetchone()
    finally:
        connection.close()

    assert run == ("success", 1)
    assert event == ("TEST.NS", "success", 2)
