"""DuckDB persistence for incremental daily market data and ingestion audit logs."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd


class DuckDBMarketDataStore:
    def __init__(self, database_path: str | Path):
        try:
            import duckdb
        except ImportError as exc:  # pragma: no cover - runtime dependency
            raise RuntimeError("duckdb is required for persistence; install requirements.txt") from exc
        self._duckdb = duckdb
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    @contextmanager
    def _connection(self):
        connection = self._duckdb.connect(str(self.path))
        try:
            yield connection
        finally:
            connection.close()

    def _initialise(self) -> None:
        with self._connection() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS daily_ohlcv (
                    yahoo_ticker VARCHAR NOT NULL,
                    trade_date DATE NOT NULL,
                    open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
                    adj_close DOUBLE, volume BIGINT,
                    dividends DOUBLE, stock_splits DOUBLE,
                    retrieved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    provider VARCHAR NOT NULL DEFAULT 'yfinance',
                    PRIMARY KEY (yahoo_ticker, trade_date)
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS market_data_ingestion_runs (
                    run_id VARCHAR PRIMARY KEY,
                    started_at TIMESTAMP NOT NULL,
                    completed_at TIMESTAMP,
                    ticker_count INTEGER NOT NULL,
                    status VARCHAR NOT NULL,
                    summary_json JSON
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS market_data_ingestion_events (
                    event_id VARCHAR PRIMARY KEY,
                    run_id VARCHAR NOT NULL,
                    yahoo_ticker VARCHAR NOT NULL,
                    started_at TIMESTAMP NOT NULL,
                    completed_at TIMESTAMP NOT NULL,
                    status VARCHAR NOT NULL,
                    records_persisted INTEGER NOT NULL,
                    quality_json JSON,
                    error_message VARCHAR
                )
            """)

    def latest_trade_date(self, ticker: str) -> date | None:
        with self._connection() as con:
            row = con.execute(
                "SELECT MAX(trade_date) FROM daily_ohlcv WHERE yahoo_ticker = ?", [ticker]
            ).fetchone()
        return row[0] if row and row[0] else None

    def persist_prices(self, ticker: str, frame: pd.DataFrame) -> int:
        data = frame.copy().reset_index()
        if "trade_date" not in data.columns:
            data = data.rename(columns={data.columns[0]: "trade_date"})
        data["trade_date"] = pd.to_datetime(data["trade_date"], utc=True).dt.date
        mapping = {
            "Open": "open", "High": "high", "Low": "low", "Close": "close",
            "Adj Close": "adj_close", "Volume": "volume", "Dividends": "dividends",
            "Stock Splits": "stock_splits",
        }
        rows = pd.DataFrame({
            "yahoo_ticker": ticker,
            "trade_date": data["trade_date"],
            **{target: data.get(source, None) for source, target in mapping.items()},
            "retrieved_at": datetime.now(UTC).replace(tzinfo=None),
            "provider": "yfinance",
        })
        rows["volume"] = pd.to_numeric(rows["volume"], errors="coerce").astype("int64")
        with self._connection() as con:
            con.register("incoming_market_rows", rows)
            con.execute("BEGIN TRANSACTION")
            try:
                con.execute("""
                    INSERT INTO daily_ohlcv BY NAME
                    SELECT yahoo_ticker, trade_date, open, high, low, close, adj_close,
                           volume, dividends, stock_splits, retrieved_at, provider
                    FROM incoming_market_rows
                    ON CONFLICT (yahoo_ticker, trade_date) DO UPDATE SET
                        open = excluded.open, high = excluded.high, low = excluded.low,
                        close = excluded.close, adj_close = excluded.adj_close,
                        volume = excluded.volume, dividends = excluded.dividends,
                        stock_splits = excluded.stock_splits,
                        retrieved_at = excluded.retrieved_at, provider = excluded.provider
                """)
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
            finally:
                con.unregister("incoming_market_rows")
        return len(rows)

    def start_run(self, run_id: str, started_at: datetime, ticker_count: int) -> None:
        with self._connection() as con:
            con.execute(
                "INSERT INTO market_data_ingestion_runs VALUES (?, ?, NULL, ?, 'running', NULL)",
                [run_id, started_at.replace(tzinfo=None), ticker_count],
            )

    def finish_run(self, run_id: str, completed_at: datetime, status: str, summary: dict) -> None:
        import json
        with self._connection() as con:
            con.execute(
                "UPDATE market_data_ingestion_runs SET completed_at = ?, status = ?, summary_json = ? WHERE run_id = ?",
                [completed_at.replace(tzinfo=None), status, json.dumps(summary, default=str), run_id],
            )

    def log_ticker(self, run_id: str, ticker: str, started_at: datetime,
                   completed_at: datetime, status: str, records: int,
                   quality: dict, error: str | None = None) -> None:
        import json
        from uuid import uuid4
        with self._connection() as con:
            con.execute(
                "INSERT INTO market_data_ingestion_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [str(uuid4()), run_id, ticker, started_at.replace(tzinfo=None),
                 completed_at.replace(tzinfo=None), status, records,
                 json.dumps(quality, default=str), error],
            )
