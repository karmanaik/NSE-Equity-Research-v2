"""Resilient, incremental Yahoo Finance market-data ingestion.

This module deliberately accepts an injected fetcher and sleeper so its retry,
normalization, and persistence behaviour can be tested without network access.
"""
from __future__ import annotations

import json
import random
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from nse_equity_research.common.data_quality import assess_price_quality

PRICE_COLUMNS = ["Open", "High", "Low", "Close", "Adj Close", "Volume", "Dividends", "Stock Splits"]


@dataclass
class IngestionConfig:
    initial_period: str = "5y"
    interval: str = "1d"
    max_attempts: int = 4
    backoff_seconds: float = 2.0
    max_backoff_seconds: float = 30.0
    request_pause_seconds: float = 1.0
    auto_adjust: bool = False
    actions: bool = True


@dataclass
class TickerIngestionResult:
    ticker: str
    status: str
    rows_received: int = 0
    rows_written: int = 0
    start_date: str | None = None
    end_date: str | None = None
    quality_grade: str | None = None
    quality_issues: list[str] | None = None
    attempts: int = 0
    error: str | None = None


def _safe_ticker_name(ticker: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker)


def normalize_yahoo_history(ticker: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize yfinance history to stable columns and a date key."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["yahoo_ticker", "trade_date", *PRICE_COLUMNS, "retrieved_at_utc"])
    data = frame.copy()
    # yfinance can return a MultiIndex even for a single ticker depending on call options/version.
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = [str(col[0]) for col in data.columns]
    data.columns = [str(col).strip() for col in data.columns]
    for column in PRICE_COLUMNS:
        if column not in data.columns:
            if column in {"Adj Close", "Dividends", "Stock Splits"}:
                data[column] = data["Close"] if column == "Adj Close" and "Close" in data else 0.0
            else:
                data[column] = pd.NA
    index = pd.to_datetime(data.index, errors="coerce")
    if getattr(index, "tz", None) is not None:
        index = index.tz_convert("Asia/Kolkata").tz_localize(None)
    data["trade_date"] = index.date
    data = data.reset_index(drop=True)
    data["yahoo_ticker"] = ticker.upper()
    data["retrieved_at_utc"] = datetime.now(UTC).isoformat()
    for column in PRICE_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data["Volume"] = data["Volume"].astype("Int64")
    data = data[["yahoo_ticker", "trade_date", *PRICE_COLUMNS, "retrieved_at_utc"]]
    data = data.dropna(subset=["trade_date"]).drop_duplicates(["yahoo_ticker", "trade_date"], keep="last")
    return data.sort_values("trade_date").reset_index(drop=True)


def validate_ohlcv_integrity(frame: pd.DataFrame) -> list[str]:
    """Return hard integrity violations without imputing or filling missing values."""
    if frame.empty:
        return []
    issues: list[str] = []
    required = ["Open", "High", "Low", "Close", "Volume"]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        return [f"missing_required_columns:{','.join(missing)}"]
    numeric = frame[required].apply(pd.to_numeric, errors="coerce")
    prices = numeric[["Open", "High", "Low", "Close"]]
    if (prices.le(0) & prices.notna()).any().any():
        issues.append("non_positive_price")
    if (numeric["Volume"] < 0).any():
        issues.append("negative_volume")
    complete = prices.notna().all(axis=1)
    invalid = complete & (
        (numeric["High"] < numeric[["Open", "Low", "Close"]].max(axis=1))
        | (numeric["Low"] > numeric[["Open", "High", "Close"]].min(axis=1))
    )
    if invalid.any():
        issues.append("invalid_ohlc_relationship")
    return issues


def fetch_with_retry(
    ticker: str,
    fetcher: Callable[[str, date | None], pd.DataFrame],
    config: IngestionConfig,
    sleeper: Callable[[float], None] = time.sleep,
    random_fn: Callable[[], float] = random.random,
    since: date | None = None,
) -> tuple[pd.DataFrame, int]:
    """Fetch ticker history with bounded exponential backoff and jitter."""
    last_error: Exception | None = None
    for attempt in range(1, max(1, config.max_attempts) + 1):
        try:
            frame = fetcher(ticker, since)
            # An empty incremental response is normal on non-trading days or when
            # the provider has no new bar. Exceptions, not empty data, trigger retries.
            return (frame if frame is not None else pd.DataFrame()), attempt
        except Exception as exc:  # network/provider exceptions are retried  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            last_error = exc
        if attempt < config.max_attempts:
            base_delay = min(config.max_backoff_seconds, config.backoff_seconds * (2 ** (attempt - 1)))
            retry_after = getattr(last_error, "retry_after", None)
            try:
                provider_delay = max(0.0, float(retry_after)) if retry_after is not None else 0.0
            except (TypeError, ValueError):
                provider_delay = 0.0
            jittered = base_delay + random_fn() * min(1.0, base_delay * 0.1)
            sleeper(min(config.max_backoff_seconds, max(jittered, provider_delay)))
    raise RuntimeError(f"{ticker}: fetch failed after {config.max_attempts} attempts: {last_error}") from last_error


def _read_existing(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_parquet(path)


def merge_incremental_history(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame:
    """Merge revisions by ticker/date, preferring the most recently fetched row."""
    if existing.empty:
        merged = incoming.copy()
    elif incoming.empty:
        merged = existing.copy()
    else:
        merged = pd.concat([existing, incoming], ignore_index=True)
    if merged.empty:
        return merged
    merged["trade_date"] = pd.to_datetime(merged["trade_date"], errors="coerce").dt.date
    merged = merged.dropna(subset=["trade_date"])
    if "retrieved_at_utc" in merged:
        merged = merged.sort_values("retrieved_at_utc")
    merged = merged.drop_duplicates(["yahoo_ticker", "trade_date"], keep="last")
    return merged.sort_values(["yahoo_ticker", "trade_date"]).reset_index(drop=True)


def _persist_duckdb(
    database_path: Path, frame: pd.DataFrame, run_id: str, ticker: str,
    status: str, rows_received: int, rows_written: int, started_at: datetime,
    completed_at: datetime, quality_grade: str | None, error_message: str | None = None,
) -> None:
    """Upsert normalized daily bars and write a per-ticker pipeline audit record."""
    import duckdb

    database_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(database_path))
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS daily_ohlcv (
                yahoo_ticker VARCHAR NOT NULL, trade_date DATE NOT NULL,
                open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, adj_close DOUBLE,
                volume BIGINT, dividends DOUBLE, stock_splits DOUBLE,
                retrieved_at TIMESTAMP, provider VARCHAR DEFAULT 'yfinance',
                PRIMARY KEY (yahoo_ticker, trade_date)
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_ticker_runs (
                run_id VARCHAR NOT NULL, yahoo_ticker VARCHAR NOT NULL,
                status VARCHAR NOT NULL, rows_received INTEGER NOT NULL,
                rows_written INTEGER NOT NULL, started_at TIMESTAMP NOT NULL,
                completed_at TIMESTAMP NOT NULL, quality_grade VARCHAR,
                error_message VARCHAR,
                PRIMARY KEY (run_id, yahoo_ticker)
            )
        """)
        if not frame.empty:
            db_frame = frame.rename(columns={
                "Open": "open", "High": "high", "Low": "low", "Close": "close",
                "Adj Close": "adj_close", "Volume": "volume", "Dividends": "dividends",
                "Stock Splits": "stock_splits",
            }).copy()
            db_frame["retrieved_at"] = pd.to_datetime(db_frame["retrieved_at_utc"], utc=True).dt.tz_localize(None)
            db_frame = db_frame[["yahoo_ticker", "trade_date", "open", "high", "low", "close",
                                 "adj_close", "volume", "dividends", "stock_splits", "retrieved_at"]]
            con.register("incoming_bars", db_frame)
            con.execute("""
                INSERT OR REPLACE INTO daily_ohlcv
                SELECT yahoo_ticker, trade_date, open, high, low, close, adj_close,
                       CAST(volume AS BIGINT), dividends, stock_splits, retrieved_at, 'yfinance'
                FROM incoming_bars
            """)
            con.unregister("incoming_bars")
        con.execute("""
            INSERT OR REPLACE INTO pipeline_ticker_runs
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [run_id, ticker, status, rows_received, rows_written,
              started_at.replace(tzinfo=None), completed_at.replace(tzinfo=None),
              quality_grade, error_message])
    finally:
        con.close()



def _persist_pipeline_summary(database_path: Path, summary: dict) -> None:
    """Persist one run-level summary for operational monitoring."""
    import duckdb

    con = duckdb.connect(str(database_path))
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id VARCHAR PRIMARY KEY, started_at TIMESTAMP NOT NULL,
                completed_at TIMESTAMP NOT NULL, ticker_count INTEGER NOT NULL,
                successful INTEGER NOT NULL, no_new_data INTEGER NOT NULL,
                failed INTEGER NOT NULL, rows_received INTEGER NOT NULL,
                summary_json VARCHAR NOT NULL
            )
        """)
        con.execute("""
            INSERT OR REPLACE INTO pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [summary["run_id"],
              datetime.fromisoformat(summary["started_at_utc"]).replace(tzinfo=None),
              datetime.fromisoformat(summary["completed_at_utc"]).replace(tzinfo=None),
              summary["ticker_count"], summary["successful"], summary["no_new_data"],
              summary["failed"], summary["rows_received"], json.dumps(summary)])
    finally:
        con.close()


def run_market_data_ingestion(
    tickers: list[str],
    historical_dir: str | Path,
    database_path: str | Path,
    config: IngestionConfig | None = None,
    fetcher: Callable[[str, date | None], pd.DataFrame] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
    reports_dir: str | Path | None = None,
) -> dict:
    """Run an auditable sequential ingestion for a supplied ticker list.

    The fetcher contract accepts (ticker, since_date). The default implementation
    requests the configured initial period; existing Parquet history is merged
    locally, so no rows are lost if Yahoo returns overlapping dates.
    """
    cfg = config or IngestionConfig()
    if fetcher is None:
        import yfinance as yf

        def fetcher(symbol: str, since: date | None) -> pd.DataFrame:
            kwargs = {"interval": cfg.interval, "auto_adjust": cfg.auto_adjust, "actions": cfg.actions,
                      "raise_errors": True}
            if since:
                kwargs["start"] = since.isoformat()
                kwargs["end"] = (date.today() + timedelta(days=1)).isoformat()
            else:
                kwargs["period"] = cfg.initial_period
            return yf.Ticker(symbol).history(**kwargs)

    history_root = Path(historical_dir)
    history_root.mkdir(parents=True, exist_ok=True)
    db_path = Path(database_path)
    run_id = str(uuid.uuid4())
    started = datetime.now(UTC)
    results: list[TickerIngestionResult] = []

    for ticker in list(dict.fromkeys(t.strip().upper() for t in tickers if t and t.strip())):
        ticker_path = history_root / f"{_safe_ticker_name(ticker)}.parquet"
        ticker_started = datetime.now(UTC)
        existing = _read_existing(ticker_path)
        since = None
        if not existing.empty:
            dates = pd.to_datetime(existing["trade_date"], errors="coerce").dropna()
            if not dates.empty:
                # Re-fetch a short overlap so Yahoo revisions and recently posted
                # corporate-action adjustments can replace the last few stored bars.
                since = max(date(1900, 1, 1), dates.max().date() - timedelta(days=5))
        try:
            raw, attempts = fetch_with_retry(ticker, fetcher, cfg, sleeper=sleeper, since=since)
            incoming = normalize_yahoo_history(ticker, raw)
            integrity_issues = validate_ohlcv_integrity(incoming)
            if integrity_issues:
                raise ValueError(f"OHLCV integrity validation failed: {', '.join(integrity_issues)}")
            merged = merge_incremental_history(existing, incoming)
            quality_input = merged.rename(columns={"Adj Close": "Adj_Close"})
            quality = assess_price_quality(quality_input.rename(columns={
                "Open": "Open", "High": "High", "Low": "Low", "Close": "Close", "Volume": "Volume"
            }))
            if not merged.empty:
                temporary = ticker_path.with_suffix(".parquet.tmp")
                # A stale temporary file from an interrupted prior write is never
                # treated as authoritative; rewrite it atomically from merged history.
                if temporary.exists():
                    temporary.unlink()
                merged.to_parquet(temporary, index=False)
                temporary.replace(ticker_path)
            result = TickerIngestionResult(
                ticker=ticker, status="success" if not incoming.empty else "no_new_data",
                rows_received=len(incoming), rows_written=len(merged),
                start_date=str(merged["trade_date"].min()) if not merged.empty else None,
                end_date=str(merged["trade_date"].max()) if not merged.empty else None,
                quality_grade=quality["grade"],
                quality_issues=[*quality["issues"], *integrity_issues], attempts=attempts,
            )
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            result = TickerIngestionResult(ticker=ticker, status="failed", attempts=cfg.max_attempts,
                                           error=str(exc)[:1000])
        try:
            _persist_duckdb(
                db_path, incoming if result.status != "failed" else pd.DataFrame(),
                run_id, ticker, result.status, result.rows_received, result.rows_written,
                ticker_started, datetime.now(UTC), result.quality_grade, result.error,
            )
        except Exception as db_exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            # A failed database write is surfaced as a failed ticker run even if the
            # local Parquet snapshot was safely written.
            result.status = "failed"
            result.error = f"DuckDB persistence failed: {str(db_exc)[:800]}"
        results.append(result)
        if cfg.request_pause_seconds > 0:
            sleeper(cfg.request_pause_seconds)

    completed = datetime.now(UTC)
    summary = {
        "run_id": run_id, "provider": "yfinance", "started_at_utc": started.isoformat(),
        "completed_at_utc": completed.isoformat(), "ticker_count": len(results),
        "successful": sum(r.status == "success" for r in results),
        "no_new_data": sum(r.status == "no_new_data" for r in results),
        "failed": sum(r.status == "failed" for r in results),
        "rows_received": sum(r.rows_received for r in results),
        "tickers": [asdict(r) for r in results],
        "warning": "Coverage is limited to the supplied ticker list; Yahoo Finance does not certify a complete NSE universe.",
    }
    report_root = Path(reports_dir) if reports_dir is not None else history_root.parent / "reports"
    report_path = report_root / f"market_ingestion_{started.strftime('%Y%m%dT%H%M%SZ')}_{run_id[:8]}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    try:
        _persist_pipeline_summary(db_path, summary)
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        summary["database_run_summary_error"] = str(exc)[:800]
        report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
