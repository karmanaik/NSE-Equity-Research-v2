"""Eligibility audit for point-in-time fundamental backtesting.

Yahoo Finance statement snapshots in this project currently record retrieval
time, not reliable public-availability time. This module blocks a backtest when
that distinction cannot be established.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

import pandas as pd


def audit_fundamental_backtest_readiness(
    snapshots: Iterable[dict], *, minimum_months: int = 12, minimum_span_days: int = 365
) -> dict:
    """Check timestamp evidence required before any point-in-time fundamental test.

    Accepted availability keys are explicit only: ``fundamentals_available_at_utc``,
    ``available_at_utc`` or ``published_at_utc``. Retrieval time is never substituted.
    """
    if minimum_months < 2 or minimum_span_days < 30:
        raise ValueError("minimum_months must be >=2 and minimum_span_days >=30")
    rows = list(snapshots or [])
    if not rows:
        return {"status": "BLOCKED_NO_ARCHIVED_SNAPSHOTS", "snapshot_count": 0,
                "eligible_tickers": [], "ticker_audit": [],
                "limitations": ["No archived fundamental snapshots were supplied."]}

    by_ticker: dict[str, list[dict]] = defaultdict(list)
    missing_ticker = 0
    for row in rows:
        ticker = str(row.get("ticker") or "").strip()
        if not ticker:
            missing_ticker += 1
            continue
        by_ticker[ticker].append(row)

    ticker_audit = []
    eligible = []
    for ticker, items in sorted(by_ticker.items()):
        parsed = []
        missing_availability = 0
        invalid_order = 0
        for item in items:
            retrieved = pd.to_datetime(item.get("retrieved_at_utc"), errors="coerce", utc=True)
            availability_value = next((item.get(key) for key in (
                "fundamentals_available_at_utc", "available_at_utc", "published_at_utc"
            ) if item.get(key)), None)
            available = pd.to_datetime(availability_value, errors="coerce", utc=True)
            if pd.isna(available):
                missing_availability += 1
                continue
            if pd.isna(retrieved) or available > retrieved:
                invalid_order += 1
                continue
            parsed.append(available)
        distinct_months = len({value.strftime("%Y-%m") for value in parsed})
        span_days = int((max(parsed) - min(parsed)).days) if len(parsed) >= 2 else 0
        is_ready = (missing_availability == 0 and invalid_order == 0
                    and distinct_months >= minimum_months and span_days >= minimum_span_days)
        if is_ready:
            eligible.append(ticker)
        ticker_audit.append({
            "ticker": ticker, "snapshot_count": len(items),
            "snapshots_with_valid_availability_time": len(parsed),
            "missing_availability_time": missing_availability,
            "invalid_availability_retrieval_order": invalid_order,
            "distinct_availability_months": distinct_months, "availability_span_days": span_days,
            "status": "ELIGIBLE_FOR_FURTHER_REVIEW" if is_ready else "BLOCKED",
        })

    ready = bool(by_ticker) and len(eligible) == len(by_ticker) and missing_ticker == 0
    return {
        "status": "ELIGIBLE_FOR_FURTHER_REVIEW" if ready else "BLOCKED_POINT_IN_TIME_DATA",
        "snapshot_count": len(rows), "ticker_count": len(by_ticker),
        "rows_missing_ticker": missing_ticker, "eligible_tickers": eligible,
        "ticker_audit": ticker_audit,
        "minimum_months": minimum_months, "minimum_span_days": minimum_span_days,
        "limitations": [
            "A timestamp audit is a prerequisite, not proof that provider facts are unrevised or complete.",
            "Availability timestamps must represent when the information became public, not when it was retrieved.",
            "Yahoo Finance snapshots collected by this project currently do not reliably supply public-availability timestamps; point-in-time fundamental backtesting remains blocked unless independently sourced and validated timestamps are added.",
            "Survivorship-controlled historical universe membership is a separate requirement and is not tested here.",
        ],
    }
