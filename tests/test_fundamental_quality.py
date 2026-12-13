import pandas as pd

from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot
from nse_equity_research.fundamental.normalization import normalize_statement_rows
from nse_equity_research.fundamental.quality import (
    assess_statement_facts,
    quarterly_ytd_to_discrete,
    statement_consistency_checks,
)


def _facts():
    snapshot = {
        "ticker": "TEST.NS",
        "retrieved_at_utc": "2026-12-09T10:00:00+00:00",
        "provider": "yfinance",
        "info": {"currency": "INR"},
        "statements": {
            "balance_annual": [
                {"metric": "Total Assets", "period_end": "2024-03-31", "value": 150},
                {"metric": "Total Liabilities", "period_end": "2024-03-31", "value": 90},
                {"metric": "Stockholders Equity", "period_end": "2024-03-31", "value": 60},
            ]
        },
    }
    return normalize_statement_rows(snapshot)


def test_normalization_explicitly_marks_statement_basis_unknown():
    facts = _facts()
    assert facts["statement_basis"].eq("unknown").all()
    assert facts["availability_date"].isna().all()


def test_quality_report_does_not_equate_data_hygiene_with_issuer_quality():
    result = assess_statement_facts(_facts())
    assert "consolidated_standalone_basis_unknown" in result["issues"]
    assert "publication_availability_date_unavailable" in result["issues"]
    assert "issuer quality" in result["interpretation"]


def test_conflicting_duplicate_facts_are_detected():
    facts = _facts()
    facts = pd.concat([facts, facts.iloc[[0]].assign(value=999)], ignore_index=True)
    result = assess_statement_facts(facts)
    assert result["duplicate_keys"] == 1
    assert result["conflicting_duplicate_keys"] == 1
    assert "conflicting_duplicate_fact_values" in result["issues"]


def test_consistency_check_flags_balance_sheet_mismatch():
    facts = _facts()
    result = statement_consistency_checks(facts)
    assert result["checks_run"] == 1
    assert result["status"] == "PASS"
    facts.loc[facts["metric"] == "Total Liabilities", "value"] = 20
    result = statement_consistency_checks(facts)
    assert result["status"] == "REVIEW_REQUIRED"


def test_quarterly_values_are_not_changed_without_explicit_ytd_flag():
    quarterly = pd.DataFrame([
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2023-06-30", "value": 100},
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2023-09-30", "value": 120},
    ])
    result = quarterly_ytd_to_discrete(quarterly)
    assert result["value"].tolist() == [100, 120]
    assert result["quarterly_value_basis"].eq("reported_quarterly_unmodified").all()


def test_explicit_ytd_conversion_derives_discrete_q2_and_q3_and_q4():
    quarterly = pd.DataFrame([
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2023-06-30", "value": 100},
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2023-09-30", "value": 230},
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2023-12-31", "value": 390},
        {"ticker": "T", "statement_type": "income_quarterly", "metric": "Revenue", "period_end": "2024-03-31", "value": 500},
    ])
    annual = pd.DataFrame([
        {"ticker": "T", "statement_type": "income_annual", "metric": "Revenue", "period_end": "2024-03-31", "value": 700}
    ])
    result = quarterly_ytd_to_discrete(quarterly, annual, cumulative_ytd=True)
    assert result["value"].tolist() == [100, 130, 160, 310]
    assert result["period_basis"].eq("quarterly_discrete_derived").all()


def test_engine_exposes_quality_and_consistency_sections():
    snapshot = {
        "ticker": "T.NS", "retrieved_at_utc": "2026-12-09T10:00:00+00:00",
        "info": {"currency": "INR"},
        "statements": {"balance_annual": [
            {"metric": "Total Assets", "period_end": "2024-03-31", "value": 150},
            {"metric": "Total Liabilities", "period_end": "2024-03-31", "value": 90},
            {"metric": "Stockholders Equity", "period_end": "2024-03-31", "value": 60},
        ]},
    }
    result = analyse_fundamental_snapshot(snapshot)
    assert result["data_quality"]["grade"] in {"A", "B", "C", "D", "UNUSABLE"}
    assert result["statement_consistency"]["checks_run"] == 1
