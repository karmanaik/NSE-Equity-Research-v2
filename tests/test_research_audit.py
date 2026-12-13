import numpy as np
import pandas as pd

from nse_equity_research.common.research_audit import audit_fundamental_frame, audit_technical_frame
from nse_equity_research.fundamental.sector_models import calculate_sector_metrics
from nse_equity_research.technical.indicators import calculate_indicators


def _prices(rows=280):
    index = pd.date_range("2024-01-01", periods=rows, freq="B")
    close = pd.Series(np.linspace(100, 150, rows), index=index)
    return pd.DataFrame({
        "Open": close * 0.999,
        "High": close * 1.01,
        "Low": close * 0.99,
        "Close": close,
        "Volume": 100_000,
    }, index=index)


def test_technical_audit_passes_valid_synthetic_series():
    prices = _prices()
    indicators = calculate_indicators(prices)
    result = audit_technical_frame(prices, indicators)
    assert result["status"] == "PASS"
    assert result["issues"] == []


def test_technical_audit_detects_indicator_range_violation():
    prices = _prices()
    indicators = calculate_indicators(prices)
    indicators.loc[indicators.index[-1], "rsi_14"] = 140
    result = audit_technical_frame(prices, indicators)
    assert "indicator_out_of_range:rsi_14" in result["issues"]


def test_fundamental_audit_flags_period_basis_mismatch():
    facts = pd.DataFrame([{
        "ticker": "SAMPLE.NS", "statement_type": "income_annual", "metric": "Total Revenue",
        "period_end": "2025-03-31", "value": 100.0, "period_basis": "quarterly",
        "availability_date": None, "currency": "INR",
    }])
    result = audit_fundamental_frame(facts, {"revenue_latest": 100.0})
    assert result["status"] == "REVIEW"
    assert "period_basis_statement_type_mismatch" in result["issues"]


def test_sector_metric_with_conflicting_duplicate_is_withheld():
    facts = pd.DataFrame([
        {"period_basis": "annual", "statement_type": "income_annual", "metric": "Total Revenue", "period_end": "2025-03-31", "value": 100.0},
        {"period_basis": "annual", "statement_type": "income_annual", "metric": "Total Revenue", "period_end": "2025-03-31", "value": 120.0},
        {"period_basis": "annual", "statement_type": "balance_annual", "metric": "Research And Development", "period_end": "2025-03-31", "value": 10.0},
    ])
    result = calculate_sector_metrics(facts, {"sector": "Healthcare", "industry": "Drug Manufacturers - General"})
    assert result["sector_model"] == "pharma"
    assert result["metrics"]["rd_to_revenue"] is None
    assert "rd_to_revenue" in result["missing_metrics"]
