"""Corporate-action extraction and price-series adjustment helpers.

Raw OHLC is retained for executable-price references. Adjusted OHLC is a
separate analytical series derived from Yahoo's Adj Close / Close factor.
This is a provider adjustment, not an exchange-certified corporate-action ledger.
"""
from __future__ import annotations

import pandas as pd

PRICE_COLUMNS = ("Open", "High", "Low", "Close")


def split_adjustment_factor(frame: pd.DataFrame) -> pd.Series:
    """Return Adj Close / Close; missing or invalid factors remain NaN."""
    if "Adj Close" not in frame.columns or "Close" not in frame.columns:
        return pd.Series(float("nan"), index=frame.index, name="adjustment_factor")
    close = pd.to_numeric(frame["Close"], errors="coerce")
    adj = pd.to_numeric(frame["Adj Close"], errors="coerce")
    factor = adj.div(close.where(close > 0))
    return factor.where(factor.gt(0)).rename("adjustment_factor")


def separate_price_series(frame: pd.DataFrame) -> pd.DataFrame:
    """Preserve raw OHLC and derive adjusted OHLC without overwriting raw data."""
    out = frame.copy()
    factor = split_adjustment_factor(out)
    out["adjustment_factor"] = factor
    for column in PRICE_COLUMNS:
        if column in out.columns:
            out[f"{column.lower()}_raw"] = pd.to_numeric(out[column], errors="coerce")
            out[f"{column.lower()}_adjusted"] = out[f"{column.lower()}_raw"] * factor
    if "Adj Close" in out.columns:
        out["adj_close_adjusted"] = pd.to_numeric(out["Adj Close"], errors="coerce")
    return out


def extract_corporate_actions(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Extract Yahoo dividend and split rows from a history frame."""
    rows: list[dict] = []
    for column, action_type in (("Dividends", "DIVIDEND"), ("Stock Splits", "SPLIT")):
        if column not in frame.columns:
            continue
        values = pd.to_numeric(frame[column], errors="coerce").fillna(0)
        for date, value in values.items():
            if value == 0:
                continue
            rows.append({
                "ticker": ticker,
                "ex_date": pd.Timestamp(date).date().isoformat(),
                "action_type": action_type,
                "cash_amount": float(value) if action_type == "DIVIDEND" else None,
                "split_ratio": float(value) if action_type == "SPLIT" else None,
                "provider": "yfinance",
            })
    return pd.DataFrame(rows, columns=["ticker", "ex_date", "action_type", "cash_amount", "split_ratio", "provider"])
