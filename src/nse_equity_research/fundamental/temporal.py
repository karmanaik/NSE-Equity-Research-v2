"""Temporal integrity controls for fundamental statement snapshots.

Retrieval time is not public-availability time. This module never creates
publication timestamps from retrieval timestamps.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from itertools import pairwise

import pandas as pd

AVAILABILITY_FIELDS = ("fundamentals_available_at_utc", "available_at_utc", "published_at_utc", "availability_date")

def _utc(value):
    return pd.to_datetime(value, errors="coerce", utc=True)

def audit_statement_temporal_integrity(snapshots: Iterable[dict], *, as_of: str | date | None = None,
                                       annual_stale_days: int = 550, quarterly_stale_days: int = 220) -> dict:
    """Audit chronology, stale periods, gaps, explicit availability and possible revisions.

    Staleness and gap thresholds are review heuristics, not statutory filing deadlines.
    """
    if annual_stale_days < 1 or quarterly_stale_days < 1:
        raise ValueError("staleness thresholds must be positive")
    rows = list(snapshots or [])
    as_of_ts = _utc(as_of or pd.Timestamp.now(tz="UTC"))
    if pd.isna(as_of_ts):
        raise ValueError("as_of must be a valid date or timestamp")
    by_ticker: dict[str, list[dict]] = defaultdict(list)
    missing_ticker = 0
    for snapshot_index, snapshot in enumerate(rows):
        ticker = str(snapshot.get("ticker") or "").strip()
        if not ticker:
            missing_ticker += 1
            continue
        retrieved = _utc(snapshot.get("retrieved_at_utc"))
        for statement_type, facts in (snapshot.get("statements") or {}).items():
            basis = "annual" if "annual" in str(statement_type).lower() else "quarterly"
            for fact in facts or []:
                period = _utc(fact.get("period_end"))
                if pd.isna(period):
                    continue
                availability_raw = next((fact.get(k) for k in AVAILABILITY_FIELDS if fact.get(k)), None)
                available = _utc(availability_raw) if availability_raw else pd.NaT
                by_ticker[ticker].append({"snapshot_index": snapshot_index, "statement_type": str(statement_type),
                    "metric": str(fact.get("metric") or "").strip(), "period_end": period.normalize(),
                    "value": fact.get("value"), "retrieved_at": retrieved,
                    "available_at": available, "period_basis": basis})

    ticker_results, all_issues = [], []
    for ticker, items in sorted(by_ticker.items()):
        issues = []
        latest = max((x["period_end"] for x in items), default=pd.NaT)
        retrievals = [x["retrieved_at"] for x in items if not pd.isna(x["retrieved_at"])]
        latest_retrieved = max(retrievals) if retrievals else pd.NaT
        future = [x for x in items if not pd.isna(x["retrieved_at"]) and x["period_end"] > x["retrieved_at"].normalize()]
        missing_retrieval = sum(pd.isna(x["retrieved_at"]) for x in items)
        missing_availability = sum(pd.isna(x["available_at"]) for x in items)
        invalid_availability = sum(not pd.isna(x["available_at"]) and
            (pd.isna(x["retrieved_at"]) or x["available_at"] > x["retrieved_at"]) for x in items)
        if future: issues.append("period_end_after_retrieval")
        if missing_retrieval: issues.append("retrieval_timestamp_missing")
        if missing_availability: issues.append("public_availability_timestamp_missing")
        if invalid_availability: issues.append("availability_after_retrieval_or_unverifiable_order")

        within_snapshot_groups = defaultdict(list)
        revision_groups = defaultdict(list)
        for x in items:
            fact_key = (x["statement_type"], x["metric"], x["period_end"].date().isoformat())
            within_snapshot_groups[(x["snapshot_index"], *fact_key)].append(x)
            revision_groups[fact_key].append(x)
        duplicate_keys = [k for k, v in within_snapshot_groups.items() if len(v) > 1]
        conflicts = sum(len({str(x["value"]) for x in within_snapshot_groups[k] if x["value"] is not None}) > 1 for k in duplicate_keys)
        if duplicate_keys: issues.append("duplicate_fact_keys_within_single_snapshot")

        revisions = 0
        for versions in revision_groups.values():
            ordered = sorted([x for x in versions if not pd.isna(x["retrieved_at"])], key=lambda x: x["retrieved_at"])
            observed = [str(x["value"]) for x in ordered if x["value"] is not None and not pd.isna(x["value"])]
            if len(set(observed)) > 1: revisions += 1
        if revisions: issues.append("possible_restated_or_revised_facts")

        gaps = []
        for basis, max_gap in (("annual", 550), ("quarterly", 220)):
            dates = sorted({x["period_end"] for x in items if x["period_basis"] == basis})
            for left, right in pairwise(dates):
                days = (right-left).days
                if days > max_gap:
                    gaps.append({"period_basis": basis, "from": left.date().isoformat(),
                                 "to": right.date().isoformat(), "gap_days": days})
        if gaps: issues.append("possible_missing_reporting_periods")
        age = None if pd.isna(latest) else int((as_of_ts.normalize()-latest).days)
        has_quarterly = any(x["period_basis"] == "quarterly" for x in items)
        threshold = quarterly_stale_days if has_quarterly else annual_stale_days
        if age is not None and age > threshold: issues.append("latest_statement_period_stale")
        status = "BLOCKED" if future or missing_retrieval else "REVIEW_REQUIRED" if issues else "PASS"
        ticker_results.append({"ticker": ticker, "fact_rows": len(items),
            "latest_period_end": None if pd.isna(latest) else latest.date().isoformat(),
            "latest_retrieved_at_utc": None if pd.isna(latest_retrieved) else latest_retrieved.isoformat(),
            "statement_age_days": age, "stale_threshold_days": threshold,
            "annual_facts_present": any(x["period_basis"] == "annual" for x in items),
            "quarterly_facts_present": has_quarterly,
            "missing_public_availability_timestamps": missing_availability,
            "future_period_end_facts": len(future), "duplicate_fact_keys": len(duplicate_keys),
            "conflicting_duplicate_fact_keys": conflicts, "possible_revision_keys": revisions,
            "possible_period_gaps": gaps, "issues": issues, "status": status})
        all_issues.extend(f"{ticker}:{issue}" for issue in issues)
    if not rows: overall = "NO_SNAPSHOTS"
    elif missing_ticker or any(x["status"] == "BLOCKED" for x in ticker_results): overall = "BLOCKED"
    elif any(x["status"] == "REVIEW_REQUIRED" for x in ticker_results): overall = "REVIEW_REQUIRED"
    else: overall = "PASS"
    return {"status": overall, "as_of": as_of_ts.isoformat(), "snapshot_count": len(rows),
        "ticker_count": len(by_ticker), "rows_missing_ticker": missing_ticker,
        "ticker_audit": ticker_results, "issues": all_issues,
        "limitations": ["Statement period end is not publication or information-availability time.",
            "Retrieval timestamps are never substituted for public-availability timestamps.",
            "Yahoo Finance does not reliably provide filing timestamps, original-versus-restated versions, or complete filing history.",
            "Staleness and period-gap thresholds are review heuristics, not exchange filing rules.",
            "Annual and quarterly statement bases may be unknown; this audit does not reconcile consolidated and standalone statements.",
            "A passing hygiene audit does not make data suitable for point-in-time fundamental backtesting."],
        "point_in_time_backtest_supported": False}

def filter_facts_available_as_of(facts: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """Filter facts using explicit public availability only; never retrieval fallback."""
    if facts.empty: return facts.copy()
    col = next((c for c in AVAILABILITY_FIELDS if c in facts.columns), None)
    if col is None: return facts.iloc[0:0].copy()
    cutoff = _utc(as_of)
    if pd.isna(cutoff): raise ValueError("as_of must be a valid date or timestamp")
    available = pd.to_datetime(facts[col], errors="coerce", utc=True)
    retrieved = pd.to_datetime(facts.get("retrieved_at_utc", pd.Series(index=facts.index, dtype=object)), errors="coerce", utc=True)
    return facts.loc[available.notna() & retrieved.notna() & (available <= retrieved) & (available <= cutoff)].copy()

def calculate_ttm_from_discrete_quarters(facts: pd.DataFrame, *, ticker: str,
        statement_type: str, metric: str) -> dict:
    """Sum four consecutive quarters only when discrete-quarter basis is explicit."""
    unavailable = lambda status: {"status": status, "ttm_value": None}
    if facts.empty: return unavailable("UNAVAILABLE_NO_FACTS")
    required = {"ticker", "statement_type", "metric", "period_end", "value"}
    if not required.issubset(facts.columns): return unavailable("UNAVAILABLE_MISSING_COLUMNS")
    subset = facts[(facts.ticker == ticker) & (facts.statement_type == statement_type) & (facts.metric == metric)].copy()
    if subset.empty: return unavailable("UNAVAILABLE_NO_MATCHING_FACTS")
    discrete = subset.get("period_basis", pd.Series(index=subset.index, dtype=object)).eq("quarterly_discrete_derived")
    if "quarterly_reporting_convention" in subset.columns:
        discrete |= subset["quarterly_reporting_convention"].eq("discrete_quarter")
    subset = subset[discrete]
    if subset.empty: return unavailable("BLOCKED_QUARTERLY_BASIS_AMBIGUOUS")
    subset["_period"] = pd.to_datetime(subset.period_end, errors="coerce")
    subset["_value"] = pd.to_numeric(subset.value, errors="coerce")
    subset = subset.dropna(subset=["_period", "_value"]).sort_values("_period").drop_duplicates("_period", keep=False)
    if len(subset) < 4: return {**unavailable("UNAVAILABLE_FEWER_THAN_FOUR_DISCRETE_QUARTERS"), "available_quarters": len(subset)}
    last = subset.tail(4)
    intervals = last._period.diff().dropna().dt.days.tolist()
    if any(x < 70 or x > 115 for x in intervals):
        return {**unavailable("BLOCKED_NONCONSECUTIVE_QUARTERS"), "quarter_intervals_days": intervals}
    return {"status": "CALCULATED", "ttm_value": float(last._value.sum()),
        "period_start": last["_period"].iloc[0].date().isoformat(), "period_end": last["_period"].iloc[-1].date().isoformat(),
        "quarter_count": 4, "quarter_intervals_days": intervals,
        "method": "sum_of_four_explicitly_discrete_quarters"}
