"""Pre-backtest data-integrity gate and bias disclosures.

This gate validates input bars before indicator calculation. It cannot certify
Yahoo data, reconstruct point-in-time index membership, or eliminate survivorship
and look-ahead bias on its own.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from nse_equity_research.common.data_quality import assess_price_quality


def assess_backtest_readiness(
    prices: pd.DataFrame,
    *,
    as_of: date | None = None,
    minimum_rows: int = 252,
    stale_after_days: int = 7,
    suspicious_daily_move_pct: float = 40.0,
) -> dict[str, Any]:
    """Return BLOCKED/REVIEW_REQUIRED/READY without modifying the input frame."""
    today = as_of or date.today()
    hard: list[str] = []
    review: list[str] = []
    required = {"Open", "High", "Low", "Close", "Volume"}
    if prices is None or prices.empty:
        return {"status": "BLOCKED", "rows": 0, "hard_issues": ["empty_price_history"],
                "review_flags": [], "first_date": None, "last_date": None,
                "age_days": None, "suspicious_moves": 0, "price_quality": None,
                "bias_disclosures": _bias_disclosures()}
    missing = sorted(required - set(prices.columns))
    if missing:
        hard.append("missing_required_columns:" + ",".join(missing))
    if prices.index.has_duplicates:
        hard.append("duplicate_price_timestamps")
    if not prices.index.is_monotonic_increasing:
        hard.append("price_timestamps_not_ascending")
    dates = pd.to_datetime(prices.index, errors="coerce")
    if dates.isna().any():
        hard.append("unparseable_price_timestamps")
    if not missing:
        quality = assess_price_quality(prices)
        hard.extend(quality["issues"])
    else:
        quality = {"grade": "UNUSABLE", "score": 0, "rows": len(prices),
                   "issues": [f"missing_columns:{','.join(missing)}"]}
    if len(prices) < minimum_rows:
        review.append("insufficient_history_for_long_term_indicators")
    first_date = None
    last_date = None
    age_days = None
    if not dates.isna().all():
        first_date = dates.min().date().isoformat()
        last_date = dates.max().date().isoformat()
        age_days = (today - dates.max().date()).days
        if age_days < 0:
            hard.append("latest_price_bar_in_future")
        elif age_days > stale_after_days:
            review.append("latest_price_bar_stale")
    suspicious = 0
    if "Close" in prices.columns:
        close = pd.to_numeric(prices["Close"], errors="coerce")
        suspicious = int((close.pct_change().abs().mul(100) > suspicious_daily_move_pct).sum())
        if suspicious:
            review.append("large_price_moves_require_corporate_action_review")
    if "Adj Close" not in prices.columns:
        review.append("provider_adjusted_close_unavailable")
    for column in ("Dividends", "Stock Splits"):
        if column not in prices.columns:
            review.append(f"{column.lower().replace(' ', '_')}_field_unavailable")
    hard = list(dict.fromkeys(hard))
    review = list(dict.fromkeys(review))
    status = "BLOCKED" if hard else "REVIEW_REQUIRED" if review else "READY"
    return {"status": status, "rows": len(prices), "hard_issues": hard,
            "review_flags": review, "first_date": first_date, "last_date": last_date,
            "age_days": age_days, "suspicious_moves": suspicious,
            "price_quality": quality, "bias_disclosures": _bias_disclosures()}


def _bias_disclosures() -> list[str]:
    return [
        "Universe membership is based on the currently approved universe, not historical point-in-time membership; survivorship bias remains possible.",
        "Yahoo historical prices and corporate-action fields are unofficial provider data and are not exchange-certified.",
        "Daily OHLC bars cannot establish intraday event ordering; conservative stop-first assumptions remain necessary.",
        "Fundamental publication timestamps and point-in-time fundamentals are not available; this gate applies to price-data readiness only.",
        "A clean input-data audit does not prove a strategy has predictive validity or remove parameter-selection bias.",
    ]
