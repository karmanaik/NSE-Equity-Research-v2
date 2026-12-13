"""Offline reliability audit for stored Yahoo daily price histories.

Calendar gaps are review signals, not proof of missing exchange sessions: this
project intentionally does not maintain an exchange-certified holiday calendar.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pandas as pd

from nse_equity_research.common.corporate_actions import (
    extract_corporate_actions,
    separate_price_series,
)
from nse_equity_research.common.data_quality import assess_price_quality


def _safe_name(ticker: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker.upper())


def audit_history_frame(
    frame: pd.DataFrame,
    ticker: str,
    *,
    as_of: date | None = None,
    stale_after_days: int = 7,
    suspicious_daily_move_pct: float = 40.0,
) -> dict:
    """Assess stored history without treating holiday-adjacent gaps as failures."""
    today = as_of or date.today()
    if frame is None or frame.empty:
        return {
            "ticker": ticker, "status": "NO_DATA", "rows": 0,
            "first_date": None, "last_date": None, "age_days": None,
            "quality_grade": "UNUSABLE", "quality_score": 0,
            "hard_issues": ["history_empty"], "review_flags": [],
            "potential_calendar_gaps": 0, "suspicious_moves": 0,
            "corporate_action_rows": 0, "dividend_rows": 0, "split_rows": 0,
            "adjusted_series_available": False,
        }

    data = frame.copy()
    if "trade_date" in data.columns:
        dates = pd.to_datetime(data["trade_date"], errors="coerce")
        data.index = dates
    else:
        data.index = pd.to_datetime(data.index, errors="coerce")
    data = data.loc[~data.index.isna()].sort_index()
    hard_issues: list[str] = []
    review_flags: list[str] = []

    if data.empty:
        hard_issues.append("no_parseable_trade_dates")
        return {
            "ticker": ticker, "status": "UNUSABLE", "rows": 0,
            "first_date": None, "last_date": None, "age_days": None,
            "quality_grade": "UNUSABLE", "quality_score": 0,
            "hard_issues": hard_issues, "review_flags": review_flags,
            "potential_calendar_gaps": 0, "suspicious_moves": 0,
            "corporate_action_rows": 0, "dividend_rows": 0, "split_rows": 0,
            "adjusted_series_available": False,
        }

    if data.index.has_duplicates:
        hard_issues.append("duplicate_trade_dates")
    if not data.index.is_monotonic_increasing:
        hard_issues.append("trade_dates_not_ascending")

    # Quality checker expects OHLCV and uses the date index for duplicate/order checks.
    quality = assess_price_quality(data)
    hard_issues.extend(x for x in quality["issues"] if x not in hard_issues)

    last_date = data.index.max().date()
    first_date = data.index.min().date()
    age_days = (today - last_date).days
    if age_days > stale_after_days:
        review_flags.append("latest_bar_stale")
    if age_days < 0:
        hard_issues.append("latest_bar_in_future")

    # A gap of 4+ calendar days may include an exchange holiday. Never call it
    # a confirmed missing session without an authoritative holiday/session file.
    date_series = pd.Series(data.index.date).drop_duplicates().sort_values().reset_index(drop=True)
    potential_gaps = 0
    for previous, current in zip(date_series.iloc[:-1], date_series.iloc[1:]):
        if (current - previous).days > 4:
            potential_gaps += 1
    if potential_gaps:
        review_flags.append("potential_calendar_gaps_require_exchange_calendar_review")

    suspicious_moves = 0
    if "Close" in data.columns:
        close = pd.to_numeric(data["Close"], errors="coerce")
        returns = close.pct_change().abs() * 100
        suspicious_moves = int(returns.gt(suspicious_daily_move_pct).sum())
        if suspicious_moves:
            review_flags.append("large_daily_price_moves_require_corporate_action_review")

    actions = extract_corporate_actions(data, ticker)
    dividend_rows = int((actions["action_type"] == "DIVIDEND").sum()) if not actions.empty else 0
    split_rows = int((actions["action_type"] == "SPLIT").sum()) if not actions.empty else 0
    if "Dividends" in data.columns:
        dividends = pd.to_numeric(data["Dividends"], errors="coerce")
        if dividends.lt(0).any():
            hard_issues.append("negative_dividend_action")
    if "Stock Splits" in data.columns:
        splits = pd.to_numeric(data["Stock Splits"], errors="coerce")
        if splits.lt(0).any():
            hard_issues.append("negative_stock_split_action")

    adjusted = separate_price_series(data)
    adjusted_available = bool(
        "adjustment_factor" in adjusted
        and pd.to_numeric(adjusted["adjustment_factor"], errors="coerce").notna().any()
    )
    if not adjusted_available:
        review_flags.append("provider_adjusted_series_unavailable")

    # Recalculate a transparent grade: structural OHLC issues are hard failures;
    # review flags do not automatically invalidate the series.
    unique_hard = list(dict.fromkeys(hard_issues))
    unique_review = list(dict.fromkeys(review_flags))
    score = max(0, 100 - 20 * len(unique_hard) - 5 * len(unique_review))
    grade = "A" if not unique_hard and not unique_review else (
        "B" if score >= 80 else "C" if score >= 60 else "D" if score >= 40 else "UNUSABLE"
    )
    status = "BLOCKED" if unique_hard else "REVIEW_REQUIRED" if unique_review else "PASS"
    return {
        "ticker": ticker, "status": status, "rows": len(data),
        "first_date": first_date.isoformat(), "last_date": last_date.isoformat(),
        "age_days": age_days, "quality_grade": grade, "quality_score": score,
        "hard_issues": unique_hard, "review_flags": unique_review,
        "potential_calendar_gaps": potential_gaps, "suspicious_moves": suspicious_moves,
        "corporate_action_rows": len(actions), "dividend_rows": dividend_rows,
        "split_rows": split_rows, "adjusted_series_available": adjusted_available,
    }


def audit_history_directory(
    history_dir: str | Path,
    *,
    as_of: date | None = None,
    stale_after_days: int = 7,
    suspicious_daily_move_pct: float = 40.0,
) -> pd.DataFrame:
    """Audit all ticker Parquet files in a history directory."""
    root = Path(history_dir)
    results: list[dict] = []
    for path in sorted(root.glob("*.parquet")) if root.exists() else []:
        ticker = path.stem.upper()
        try:
            frame = pd.read_parquet(path)
            result = audit_history_frame(
                frame, ticker, as_of=as_of, stale_after_days=stale_after_days,
                suspicious_daily_move_pct=suspicious_daily_move_pct,
            )
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            result = {
                "ticker": ticker, "status": "READ_ERROR", "rows": 0,
                "first_date": None, "last_date": None, "age_days": None,
                "quality_grade": "UNUSABLE", "quality_score": 0,
                "hard_issues": [f"parquet_read_error:{str(exc)[:300]}"],
                "review_flags": [], "potential_calendar_gaps": 0,
                "suspicious_moves": 0, "corporate_action_rows": 0,
                "dividend_rows": 0, "split_rows": 0,
                "adjusted_series_available": False,
            }
        results.append(result)
    return pd.DataFrame(results)
