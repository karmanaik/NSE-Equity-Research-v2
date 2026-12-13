import pandas as pd

from nse_equity_research.fundamental.temporal import (
    audit_statement_temporal_integrity,
    calculate_ttm_from_discrete_quarters,
    filter_facts_available_as_of,
)


def _snapshot(period="2025-03-31", retrieved="2025-05-01T10:00:00Z", value=100):
    return {"ticker": "ABC.NS", "retrieved_at_utc": retrieved, "statements": {
        "income_annual": [{"metric": "Total Revenue", "period_end": period, "value": value}]}}


def test_retrieval_time_is_not_treated_as_publication_time():
    result = audit_statement_temporal_integrity([_snapshot()], as_of="2025-06-01")
    assert result["status"] == "REVIEW_REQUIRED"
    assert "public_availability_timestamp_missing" in result["ticker_audit"][0]["issues"]
    assert result["point_in_time_backtest_supported"] is False


def test_future_period_end_blocks_snapshot():
    result = audit_statement_temporal_integrity([_snapshot("2025-12-31", "2025-05-01T10:00:00Z")], as_of="2025-06-01")
    assert result["status"] == "BLOCKED"
    assert result["ticker_audit"][0]["future_period_end_facts"] == 1


def test_possible_restatement_is_flagged_not_silently_resolved():
    result = audit_statement_temporal_integrity([
        _snapshot(value=100), _snapshot(retrieved="2025-06-01T10:00:00Z", value=110)
    ], as_of="2025-06-02")
    row = result["ticker_audit"][0]
    assert row["possible_revision_keys"] == 1
    assert "possible_restated_or_revised_facts" in row["issues"]


def test_as_of_filter_requires_explicit_availability_and_retrieval_order():
    facts = pd.DataFrame([
        {"metric": "Revenue", "availability_date": "2025-04-01", "retrieved_at_utc": "2025-04-02T00:00:00Z"},
        {"metric": "PAT", "availability_date": None, "retrieved_at_utc": "2025-04-02T00:00:00Z"},
        {"metric": "EPS", "availability_date": "2025-04-03", "retrieved_at_utc": "2025-04-02T00:00:00Z"},
    ])
    result = filter_facts_available_as_of(facts, "2025-04-02")
    assert result["metric"].tolist() == ["Revenue"]


def test_ttm_refuses_ambiguous_quarterly_values():
    facts = pd.DataFrame([{"ticker": "ABC.NS", "statement_type": "income_quarterly", "metric": "Revenue",
        "period_end": d, "value": 100, "period_basis": "quarterly"}
        for d in ("2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31")])
    result = calculate_ttm_from_discrete_quarters(facts, ticker="ABC.NS", statement_type="income_quarterly", metric="Revenue")
    assert result["status"] == "BLOCKED_QUARTERLY_BASIS_AMBIGUOUS"


def test_ttm_sums_only_four_explicitly_discrete_quarters():
    facts = pd.DataFrame([{"ticker": "ABC.NS", "statement_type": "income_quarterly", "metric": "Revenue",
        "period_end": d, "value": v, "period_basis": "quarterly_discrete_derived"}
        for d, v in (("2025-03-31", 10), ("2025-06-30", 20), ("2025-09-30", 30), ("2025-12-31", 40))])
    result = calculate_ttm_from_discrete_quarters(facts, ticker="ABC.NS", statement_type="income_quarterly", metric="Revenue")
    assert result["status"] == "CALCULATED"
    assert result["ttm_value"] == 100


def test_ttm_rejects_missing_quarter():
    facts = pd.DataFrame([{"ticker": "ABC.NS", "statement_type": "income_quarterly", "metric": "Revenue",
        "period_end": d, "value": 10, "quarterly_reporting_convention": "discrete_quarter"}
        for d in ("2025-03-31", "2025-06-30", "2025-12-31", "2026-03-31")])
    result = calculate_ttm_from_discrete_quarters(facts, ticker="ABC.NS", statement_type="income_quarterly", metric="Revenue")
    assert result["status"] == "BLOCKED_NONCONSECUTIVE_QUARTERS"
