"""Offline candidate batch status report; performs no provider requests or promotions."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def build_candidate_batch_report(
    candidates: pd.DataFrame,
    registry: pd.DataFrame,
    history_coverage: pd.DataFrame | None = None,
    active_universe: pd.DataFrame | None = None,
    history_reliability: pd.DataFrame | None = None,
    *,
    historical_dir: str | Path | None = None,
) -> pd.DataFrame:
    """Combine existing artifacts into a next-action report without changing them."""
    if candidates.empty:
        return pd.DataFrame(columns=[
            "yahoo_ticker", "company_name", "identity_status", "history_capture_status",
            "history_quality_status", "active_status", "next_action", "blocking_reasons",
        ])
    reg = registry.copy() if registry is not None else pd.DataFrame()
    cov = history_coverage.copy() if history_coverage is not None else pd.DataFrame()
    active = active_universe.copy() if active_universe is not None else pd.DataFrame()
    reliability = history_reliability.copy() if history_reliability is not None else pd.DataFrame()
    for frame in (reg, cov, active, reliability):
        if "yahoo_ticker" in frame:
            frame["yahoo_ticker"] = frame["yahoo_ticker"].astype(str).str.upper().str.strip()
    if "yahoo_ticker" in reg:
        reg = reg.drop_duplicates("yahoo_ticker", keep="last")
    if "yahoo_ticker" in cov:
        cov = cov.drop_duplicates("yahoo_ticker", keep="last")
    if "ticker" in reliability and "yahoo_ticker" not in reliability:
        reliability["yahoo_ticker"] = reliability["ticker"].astype(str).str.upper().str.strip()
    if "yahoo_ticker" in reliability:
        reliability = reliability.drop_duplicates("yahoo_ticker", keep="last")
    active_tickers = set(active.get("yahoo_ticker", pd.Series(dtype=str)).astype(str).str.upper())
    rows = []
    for candidate in candidates.to_dict(orient="records"):
        ticker = str(candidate.get("yahoo_ticker", "")).upper().strip()
        match = reg[reg["yahoo_ticker"] == ticker].iloc[-1].to_dict() if "yahoo_ticker" in reg and (reg["yahoo_ticker"] == ticker).any() else {}
        coverage = cov[cov["yahoo_ticker"] == ticker].iloc[-1].to_dict() if "yahoo_ticker" in cov and (cov["yahoo_ticker"] == ticker).any() else {}
        identity = str(match.get("last_verification_status") or "never_checked")
        capture = str(match.get("prepromotion_history_status") or "not_captured")
        quality = str(coverage.get("coverage_status") or "not_audited")
        is_active = ticker in active_tickers
        reliability_row = reliability[reliability["yahoo_ticker"] == ticker].iloc[-1].to_dict() if "yahoo_ticker" in reliability and (reliability["yahoo_ticker"] == ticker).any() else {}
        reliability_status = str(reliability_row.get("status") or "not_audited")
        reasons = []
        if identity != "yahoo_equity_verified":
            reasons.append("Yahoo identity verification not passed")
        if capture != "success":
            reasons.append("Pre-promotion history capture not successful")
        if quality != "history_available_quality_checks_passed":
            reasons.append("Historical coverage quality not passed")
        if reliability_status in {"BLOCKED", "UNUSABLE", "READ_ERROR"}:
            reasons.append("Historical reliability audit found a structural blocker")
        if not is_active:
            reasons.append("Not explicitly promoted to active universe")
        if is_active:
            action = "Already active; maintain normal refresh schedule"
        elif identity != "yahoo_equity_verified":
            action = "Run budgeted Yahoo candidate verification"
        elif capture != "success":
            action = "Run/retry budgeted pre-promotion history capture"
        elif quality != "history_available_quality_checks_passed":
            action = "Run historical coverage audit and resolve quality issues"
        elif reliability_status in {"BLOCKED", "UNUSABLE", "READ_ERROR"}:
            action = "Resolve historical reliability blockers and rerun the offline audit"
        elif reliability_status == "REVIEW_REQUIRED":
            action = "Review historical freshness, calendar gaps and corporate-action flags before promotion"
        else:
            action = "Complete manual review, inspect promotion gates, then explicitly promote if eligible"
        file_exists = None
        if historical_dir is not None:
            safe = ticker.replace("/", "_")
            file_exists = (Path(historical_dir) / f"{safe}.parquet").exists()
        rows.append({
            "symbol": candidate.get("symbol", ticker.removesuffix(".NS")),
            "company_name": candidate.get("company_name", ""),
            "yahoo_ticker": ticker,
            "identity_status": identity,
            "identity_checked_at_utc": match.get("last_checked_at_utc", ""),
            "history_capture_status": capture,
            "history_capture_rows": match.get("prepromotion_history_rows", ""),
            "history_file_exists": file_exists,
            "history_quality_status": quality,
            "historical_reliability_status": reliability_status,
            "historical_reliability_grade": reliability_row.get("quality_grade", ""),
            "potential_calendar_gaps": reliability_row.get("potential_calendar_gaps", ""),
            "suspicious_daily_moves": reliability_row.get("suspicious_moves", ""),
            "corporate_action_rows": reliability_row.get("corporate_action_rows", ""),
            "history_rows_audited": coverage.get("rows", ""),
            "latest_bar_age_days": coverage.get("age_of_latest_bar_days", ""),
            "active_status": "approved_for_research" if is_active else "not_active",
            "next_action": action,
            "blocking_reasons": "; ".join(reasons),
            "scope_warning": "Yahoo candidate status is not proof of current NSE listing or complete NSE coverage",
        })
    return pd.DataFrame(rows).sort_values("yahoo_ticker").reset_index(drop=True)


def build_candidate_verification_plan(
    queue: pd.DataFrame,
    monthly_usage: dict,
    limits: dict,
    persistence_size_bytes: int,
) -> dict:
    """Create a non-mutating execution plan and budget eligibility assessment."""
    from math import ceil

    max_runs = int(limits["max_runs_per_month"])
    max_minutes = float(limits["max_reserved_minutes_per_month"])
    reserve = float(limits["reserved_minutes_per_run"])
    max_branch_mb = float(limits["max_persistence_branch_mb"])
    warning_pct = float(limits.get("warning_percent", 80))
    runs_started = int(monthly_usage.get("runs_started", 0))
    actual = float(monthly_usage.get("actual_minutes", 0.0))
    reserved = float(monthly_usage.get("reserved_minutes", 0.0))
    branch_mb = persistence_size_bytes / (1024 * 1024)
    requested_count = len(queue)
    blockers = []
    if requested_count == 0:
        blockers.append("No due candidates are queued")
    if runs_started >= max_runs:
        blockers.append("Monthly run-count limit has been reached")
    if actual + reserved + reserve > max_minutes:
        blockers.append("Monthly reserved-runtime limit would be exceeded")
    if branch_mb >= max_branch_mb:
        blockers.append("Persistence branch size limit has been reached")

    candidates = []
    for row in queue.to_dict(orient="records"):
        identity_due = bool(row.get("identity_verification_due", True))
        candidates.append({
            "yahoo_ticker": row.get("yahoo_ticker", ""),
            "identity_verification_due": identity_due,
            "previous_status": row.get("previous_status", ""),
            "history_capture_due": True,
            "expected_work": (
                ["Yahoo identity/history metadata verification", "conditional two-year history capture"]
                if identity_due else ["conditional two-year history refresh using prior identity result"]
            ),
            "note": "Provider operations are conditional; this plan does not predict exact HTTP requests or Yahoo response success.",
        })

    projected_runs = runs_started + (1 if requested_count and not blockers else 0)
    projected_minutes = actual + reserved + (reserve if requested_count and not blockers else 0)
    warnings = []
    if projected_runs >= ceil(max_runs * warning_pct / 100):
        warnings.append("Projected monthly run count reaches the configured warning threshold")
    if projected_minutes >= max_minutes * warning_pct / 100:
        warnings.append("Projected reserved runtime reaches the configured warning threshold")
    if branch_mb >= max_branch_mb * warning_pct / 100:
        warnings.append("Persistence branch size reaches the configured warning threshold")

    return {
        "plan_status": "eligible_for_budgeted_execution" if not blockers else "blocked_or_no_work",
        "network_requests_made": 0,
        "budget_reservations_made": 0,
        "registry_changes_made": 0,
        "history_files_changed": 0,
        "promotions_made": 0,
        "candidate_count_in_queue": requested_count,
        "candidates": candidates,
        "budget": {
            "runs_started": runs_started,
            "max_runs_per_month": max_runs,
            "runs_remaining_before_execution": max(0, max_runs - runs_started),
            "actual_minutes": round(actual, 2),
            "reserved_minutes": round(reserved, 2),
            "proposed_reservation_minutes": reserve if requested_count else 0,
            "max_reserved_minutes_per_month": max_minutes,
            "projected_reserved_plus_actual_minutes": round(projected_minutes, 2),
            "persistence_branch_mb": round(branch_mb, 2),
            "max_persistence_branch_mb": max_branch_mb,
        },
        "blockers": blockers,
        "warnings": warnings,
        "execution_instruction": (
            "If approved, run the existing budgeted candidate-verification queue. This plan is informational and does not reserve budget."
        ),
        "coverage_claim": "candidate_list_only_not_exchange_completeness",
    }
