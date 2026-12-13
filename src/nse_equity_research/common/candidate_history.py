"""Bounded pre-promotion Yahoo price-history capture, separate from active-universe ingestion."""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from nse_equity_research.common.ingestion import merge_incremental_history, normalize_yahoo_history


def ingest_candidate_history(
    ticker: str,
    historical_dir: str | Path,
    *,
    period: str = "2y",
    fetcher: Callable[[str, str], pd.DataFrame] | None = None,
    read_frame_fn: Callable[[Path], pd.DataFrame] | None = None,
    write_frame_fn: Callable[[pd.DataFrame, Path], None] | None = None,
) -> dict:
    """Capture Yahoo history for a verified candidate without adding it to DuckDB or active universe."""
    symbol = str(ticker).strip().upper()
    if not symbol.endswith(".NS"):
        raise ValueError("Pre-promotion history capture accepts only .NS tickers")
    if fetcher is None:
        from nse_equity_research.common.market_data import download_daily_history

        fetcher = lambda value, requested_period: download_daily_history(
            value, period=requested_period, interval="1d", auto_adjust=False, actions=True
        )
    raw = fetcher(symbol, period)
    if raw is None or raw.empty:
        return {"ticker": symbol, "status": "empty", "rows_received": 0, "rows_written": 0}
    incoming = normalize_yahoo_history(symbol, raw)
    if incoming.empty:
        return {"ticker": symbol, "status": "empty_after_normalization", "rows_received": len(raw), "rows_written": 0}
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", symbol)
    path = Path(historical_dir) / f"{safe}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    reader = read_frame_fn or (lambda value: pd.read_parquet(value))
    writer = write_frame_fn or (lambda frame, value: frame.to_parquet(value, index=False))
    existing = reader(path) if path.exists() else pd.DataFrame()
    merged = merge_incremental_history(existing, incoming)
    temp = path.with_suffix(".parquet.tmp")
    writer(merged, temp)
    temp.replace(path)
    return {
        "ticker": symbol,
        "status": "success",
        "rows_received": len(incoming),
        "rows_written": len(merged),
        "first_trade_date": str(merged["trade_date"].min()),
        "last_trade_date": str(merged["trade_date"].max()),
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "path": str(path),
        "active_universe_modified": False,
        "duckdb_modified": False,
    }
