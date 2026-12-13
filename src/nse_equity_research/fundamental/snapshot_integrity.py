"""Structural and provenance checks for archived Yahoo fundamental snapshots.

Checks observable shape and internal consistency only. Unknown provider metadata is
reported, never inferred; source values are never repaired or imputed.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from typing import Any

STATEMENT_KEYS = {
    "income_annual", "balance_annual", "cashflow_annual",
    "income_quarterly", "balance_quarterly", "cashflow_quarterly",
}
REQUIRED_ROW_KEYS = {"metric", "period_end", "value"}


def _aware_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _finite_numeric(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number)


def validate_fundamental_snapshot(snapshot: Any) -> dict[str, Any]:
    """Audit one snapshot and return explicit errors/warnings without mutating it."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(snapshot, Mapping):
        return {"status": "INVALID", "ticker": None,
                "errors": ["snapshot_root_not_object"], "warnings": [],
                "statement_row_count": 0, "duplicate_fact_key_count": 0}

    ticker = str(snapshot.get("ticker") or "").strip().upper() or None
    if not ticker:
        errors.append("ticker_missing")
    elif not ticker.endswith(".NS"):
        warnings.append("ticker_not_in_expected_yahoo_nse_suffix_format")

    if not _aware_timestamp(snapshot.get("retrieved_at_utc")):
        errors.append("retrieval_timestamp_missing_or_not_timezone_aware")
    if snapshot.get("provider") != "yfinance":
        warnings.append("provider_missing_or_not_yfinance")
    if not isinstance(snapshot.get("info"), Mapping):
        errors.append("info_not_object")
    elif not snapshot.get("info"):
        warnings.append("info_payload_empty")

    basis = str(snapshot.get("statement_basis") or "unknown").strip().casefold()
    if basis not in {"consolidated", "standalone"}:
        warnings.append("statement_basis_unknown_or_unverified")

    statements = snapshot.get("statements")
    if not isinstance(statements, Mapping):
        errors.append("statements_not_object")
        statements = {}
    unknown_statement_keys = sorted(set(statements) - STATEMENT_KEYS)
    if unknown_statement_keys:
        warnings.append("unknown_statement_keys:" + ",".join(unknown_statement_keys))

    row_count = 0
    fact_keys: list[tuple[str, str, str, str]] = []
    for statement_type, rows in statements.items():
        if not isinstance(rows, list):
            errors.append(f"{statement_type}:rows_not_array")
            continue
        for index, row in enumerate(rows):
            row_count += 1
            prefix = f"{statement_type}:row_{index}"
            if not isinstance(row, Mapping):
                errors.append(f"{prefix}:not_object")
                continue
            missing = sorted(REQUIRED_ROW_KEYS - set(row))
            if missing:
                errors.append(f"{prefix}:missing_fields:" + ",".join(missing))
                continue
            metric = str(row.get("metric") or "").strip()
            if not metric:
                errors.append(f"{prefix}:blank_metric")
            period = row.get("period_end")
            try:
                datetime.fromisoformat(str(period))
            except (TypeError, ValueError):
                errors.append(f"{prefix}:invalid_period_end")
            value = row.get("value")
            if value is not None and not _finite_numeric(value):
                errors.append(f"{prefix}:non_numeric_or_non_finite_value")
            if value is None:
                warnings.append(f"{prefix}:missing_value")
            if metric and period is not None:
                fact_keys.append((ticker or "", str(statement_type), metric.casefold(), str(period)))

    duplicates = Counter(fact_keys)
    duplicate_count = sum(count - 1 for count in duplicates.values() if count > 1)
    if duplicate_count:
        warnings.append("duplicate_statement_fact_keys")

    provider_errors = snapshot.get("errors")
    if provider_errors is not None and not isinstance(provider_errors, Mapping):
        errors.append("provider_errors_not_object")
    elif isinstance(provider_errors, Mapping) and provider_errors:
        warnings.append("provider_fetch_errors_present")

    return {
        "status": "INVALID" if errors else "REVIEW" if warnings else "PASS",
        "ticker": ticker,
        "retrieved_at_utc": snapshot.get("retrieved_at_utc"),
        "provider": snapshot.get("provider"),
        "statement_basis": basis,
        "statement_row_count": row_count,
        "duplicate_fact_key_count": duplicate_count,
        "errors": errors,
        "warnings": sorted(set(warnings)),
        "interpretation": (
            "Structural validation only. PASS does not establish financial correctness, "
            "audited statements, complete coverage, or publication availability."
        ),
    }


def audit_fundamental_snapshot_collection(snapshots: list[Any]) -> dict[str, Any]:
    """Summarize per-file validation and duplicate ticker observations."""
    results = [validate_fundamental_snapshot(item) for item in snapshots]
    tickers = [item["ticker"] for item in results if item.get("ticker")]
    duplicate_tickers = sorted(ticker for ticker, count in Counter(tickers).items() if count > 1)
    counts = Counter(item["status"] for item in results)
    collection_status = ("NO_SNAPSHOTS" if not results else
                         "INVALID" if counts["INVALID"] else
                         "REVIEW" if counts["REVIEW"] or duplicate_tickers else "PASS")
    return {
        "status": collection_status,
        "snapshots_checked": len(results),
        "pass_count": counts["PASS"],
        "review_count": counts["REVIEW"],
        "invalid_count": counts["INVALID"],
        "duplicate_tickers": duplicate_tickers,
        "results": results,
        "limitations": [
            "Validation checks structure and observable metadata, not issuer-reported correctness.",
            "Yahoo does not reliably identify consolidated versus standalone statement basis.",
            "Retrieval timestamps are not publication or public-availability timestamps.",
            "A missing provider value remains missing and is never replaced with zero.",
        ],
    }
