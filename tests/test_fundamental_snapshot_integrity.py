from copy import deepcopy

from nse_equity_research.fundamental.snapshot_integrity import (
    audit_fundamental_snapshot_collection,
    validate_fundamental_snapshot,
)


def _snapshot():
    return {
        "ticker": "ABC.NS",
        "retrieved_at_utc": "2026-12-12T10:00:00+00:00",
        "provider": "yfinance",
        "statement_basis": "unknown",
        "info": {"currency": "INR", "sector": "Industrials"},
        "statements": {
            "income_annual": [
                {"metric": "Total Revenue", "period_end": "2025-03-31", "value": 100.0},
                {"metric": "Net Income", "period_end": "2025-03-31", "value": None},
            ],
            "balance_annual": [],
        },
        "errors": {},
    }


def test_valid_structure_passes_but_unknown_statement_basis_is_visible():
    result = validate_fundamental_snapshot(_snapshot())
    assert result["status"] == "REVIEW"
    assert "statement_basis_unknown_or_unverified" in result["warnings"]
    assert result["statement_row_count"] == 2


def test_missing_timezone_aware_retrieval_timestamp_is_invalid():
    snapshot = _snapshot()
    snapshot["retrieved_at_utc"] = "2026-12-12T10:00:00"
    result = validate_fundamental_snapshot(snapshot)
    assert result["status"] == "INVALID"
    assert "retrieval_timestamp_missing_or_not_timezone_aware" in result["errors"]


def test_malformed_statement_rows_are_flagged_without_repair():
    snapshot = _snapshot()
    snapshot["statements"]["income_annual"].append(
        {"metric": "Bad", "period_end": "not-a-date", "value": float("inf")}
    )
    result = validate_fundamental_snapshot(snapshot)
    assert result["status"] == "INVALID"
    assert any("invalid_period_end" in error for error in result["errors"])
    assert any("non_numeric_or_non_finite_value" in error for error in result["errors"])
    assert snapshot["statements"]["income_annual"][-1]["value"] == float("inf")


def test_duplicate_statement_facts_are_reported_as_warning():
    snapshot = _snapshot()
    snapshot["statements"]["income_annual"].append(
        {"metric": "Total Revenue", "period_end": "2025-03-31", "value": 100.0}
    )
    result = validate_fundamental_snapshot(snapshot)
    assert result["duplicate_fact_key_count"] == 1
    assert "duplicate_statement_fact_keys" in result["warnings"]


def test_missing_values_are_not_replaced_with_zero():
    snapshot = _snapshot()
    result = validate_fundamental_snapshot(snapshot)
    assert snapshot["statements"]["income_annual"][1]["value"] is None
    assert any("missing_value" in warning for warning in result["warnings"])


def test_non_object_snapshot_is_invalid():
    assert validate_fundamental_snapshot(None)["status"] == "INVALID"


def test_collection_reports_duplicate_tickers_and_status_counts():
    first = _snapshot()
    second = deepcopy(first)
    result = audit_fundamental_snapshot_collection([first, second])
    assert result["status"] == "REVIEW"
    assert result["duplicate_tickers"] == ["ABC.NS"]
    assert result["snapshots_checked"] == 2


def test_engine_exposes_snapshot_integrity_section():
    from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot
    result = analyse_fundamental_snapshot(_snapshot())
    assert result["snapshot_integrity"]["ticker"] == "ABC.NS"
    assert result["snapshot_integrity"]["status"] == "REVIEW"


def test_empty_collection_is_not_reported_as_success():
    assert audit_fundamental_snapshot_collection([])["status"] == "NO_SNAPSHOTS"
