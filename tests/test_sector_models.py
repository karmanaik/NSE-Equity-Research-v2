import pandas as pd

from nse_equity_research.fundamental.sector_models import (
    calculate_sector_metrics,
    classify_sector,
)


def _facts(rows):
    return pd.DataFrame(rows, columns=["metric", "period_end", "value", "period_basis", "statement_type"])


def test_sector_classification_prefers_specific_models():
    assert classify_sector("Financial Services", "Private Banks") == "bank"
    assert classify_sector("Financial Services", "Consumer Finance") == "nbfc"
    assert classify_sector("Healthcare", "Drug Manufacturers - Specialty & Generic") == "pharma"
    assert classify_sector("Technology", "IT Services") == "it_services"


def test_bank_model_does_not_invent_unavailable_regulatory_metrics():
    facts = _facts([
        ("Total Revenue", "2025-03-31", 1000.0, "annual", "income_stmt_annual"),
    ])
    result = calculate_sector_metrics(facts, {"sector": "Financial Services", "industry": "Banks - Regional"})
    assert result["sector_model"] == "bank"
    assert result["available_metrics"] == {}
    assert "gross_npa_pct" in result["missing_metrics"]
    assert "CASA ratio" in result["unavailable_provider_data"]
    assert result["status"] == "PARTIAL_SECTOR_DATA"


def test_pharma_rd_intensity_only_when_both_values_are_present():
    facts = _facts([
        ("Total Revenue", "2025-03-31", 500.0, "annual", "income_stmt_annual"),
        ("Research And Development", "2025-03-31", 25.0, "annual", "income_stmt_annual"),
    ])
    result = calculate_sector_metrics(facts, {"sector": "Healthcare", "industry": "Pharmaceuticals"})
    assert result["sector_model"] == "pharma"
    assert result["metrics"]["rd_to_revenue"] == 0.05
    assert result["available_metrics"]["rd_to_revenue"] == 0.05


def test_quarterly_facts_are_not_mixed_into_annual_sector_metrics():
    facts = _facts([
        ("Research And Development", "2025-03-31", 10.0, "quarterly", "income_stmt_quarterly"),
        ("Total Revenue", "2025-03-31", 100.0, "annual", "income_stmt_annual"),
    ])
    result = calculate_sector_metrics(facts, {"sector": "Healthcare", "industry": "Pharmaceuticals"})
    assert result["metrics"]["rd_to_revenue"] is None


def test_unknown_sector_falls_back_to_general_without_fabricated_data():
    result = calculate_sector_metrics(pd.DataFrame(), {"sector": "Unknown", "industry": "Unknown"})
    assert result["sector_model"] == "general"
    assert result["coverage_pct"] == 0.0
    assert result["status"] == "PARTIAL_SECTOR_DATA"
