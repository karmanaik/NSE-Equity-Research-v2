"""Yahoo Finance market-data access. Import yfinance lazily for offline testability."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pandas as pd

REQUIRED_PRICE_COLUMNS = {"Open", "High", "Low", "Close", "Volume"}


def download_daily_history(
    ticker: str,
    period: str = "1y",
    interval: str = "1d",
    auto_adjust: bool = False,
    actions: bool = True,
    start: str | None = None,
    end: str | None = None,
) -> pd.DataFrame:
    """Download one ticker's daily history without silently adjusting raw OHLC.

    yfinance is imported inside this function so modules can be unit-tested without
    installing the network-facing provider dependency.
    """
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - depends on runtime installation
        raise RuntimeError("yfinance is required for live downloads; install requirements.txt") from exc

    history_args: dict[str, Any] = {
        "interval": interval,
        "auto_adjust": auto_adjust,
        "actions": actions,
        "raise_errors": False,
    }
    if start:
        history_args["start"] = start
        if end:
            history_args["end"] = end
    else:
        history_args["period"] = period

    frame = yf.Ticker(ticker).history(**history_args)
    if frame is None or frame.empty:
        return pd.DataFrame()
    missing = REQUIRED_PRICE_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"{ticker}: missing expected columns {sorted(missing)}")
    frame = frame.copy()
    frame.index.name = "trade_date"
    frame["yahoo_ticker"] = ticker
    frame["retrieved_at_utc"] = datetime.now(UTC).isoformat()
    return frame


def download_with_pause(ticker: str, pause_seconds: float = 1.0, **kwargs) -> pd.DataFrame:
    import time

    result = download_daily_history(ticker, **kwargs)
    if pause_seconds > 0:
        time.sleep(pause_seconds)
    return result
