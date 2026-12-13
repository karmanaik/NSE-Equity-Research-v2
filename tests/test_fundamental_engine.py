
from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot
from nse_equity_research.fundamental.metrics import calculate_annual_metrics
from nse_equity_research.fundamental.normalization import normalize_statement_rows
from nse_equity_research.fundamental.scoring import score_fundamentals


def sample_snapshot():
    statements = {}
    data = {
        "Total Revenue": [100.0, 120.0, 144.0, 172.8],
        "Net Income": [10.0, 13.0, 16.0, 20.0],
        "Basic EPS": [5.0, 6.0, 7.0, 8.0],
        "Stockholders Equity": [50.0, 60.0, 70.0, 80.0],
        "Total Assets": [100.0, 110.0, 120.0, 130.0],
        "Total Debt": [20.0, 18.0, 15.0, 10.0],
        "Cash And Cash Equivalents": [5.0, 6.0, 7.0, 8.0],
        "Operating Income": [15.0, 18.0, 22.0, 26.0],
        "Interest Expense": [3.0, 3.0, 3.0, 2.0],
        "Operating Cash Flow": [12.0, 15.0, 18.0, 24.0],
        "Free Cash Flow": [5.0, 7.0, 9.0, 12.0],
        "Gross Profit": [40.0, 48.0, 58.0, 69.0],
        "Current Assets": [30.0, 35.0, 40.0, 45.0],
        "Current Liabilities": [15.0, 16.0, 17.0, 18.0],
    }
    years = ["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"]
    for statement_type, names in {
        "income_annual": ["Total Revenue", "Net Income", "Basic EPS", "Operating Income", "Interest Expense", "Gross Profit"],
        "balance_annual": ["Stockholders Equity", "Total Assets", "Total Debt", "Cash And Cash Equivalents", "Current Assets", "Current Liabilities"],
        "cashflow_annual": ["Operating Cash Flow", "Free Cash Flow"],
    }.items():
        statements[statement_type] = [
            {"metric": name, "period_end": year, "value": data[name][i]}
            for name in names for i, year in enumerate(years)
        ]
    return {"ticker": "TEST.NS", "provider": "yfinance", "retrieved_at_utc": "2026-12-09T00:00:00+00:00",
            "info": {"currency": "INR", "marketCap": 1000, "trailingPE": 20, "priceToBook": 2},
            "statements": statements, "errors": {}}


def test_normalization_keeps_missing_as_null_and_separates_quarterly():
    snapshot = sample_snapshot()
    snapshot["statements"]["income_quarterly"] = [
        {"metric": "Total Revenue", "period_end": "2024-06-30", "value": None}
    ]
    facts = normalize_statement_rows(snapshot)
    assert len(facts) == 57
    assert facts.loc[facts["period_basis"] == "quarterly", "value"].isna().all()


def test_metrics_calculate_ratios_and_growth_from_annual_facts():
    snapshot = sample_snapshot()
    metrics = calculate_annual_metrics(normalize_statement_rows(snapshot), snapshot["info"])
    assert metrics["revenue_latest"] == 172.8
    assert metrics["roe"] == 0.25
    assert metrics["operating_margin"] is not None
    assert metrics["revenue_cagr_3y"] is not None
    assert metrics["trailing_pe"] == 20


def test_scoring_withholds_overall_when_coverage_insufficient():
    result = score_fundamentals({"revenue_cagr_3y": 0.2, "pat_cagr_3y": 0.2,
                                 "roe": 0.2, "operating_margin": 0.2,
                                 "debt_to_equity": 0.2, "interest_coverage": 5,
                                 "cfo_to_pat": 1.2, "free_cash_flow_latest": 10,
                                 "trailing_pe": 20, "price_to_book": 2})
    assert result["dimensions_available"] == 5
    assert result["overall_score"] is not None


def test_engine_reports_unavailable_governance_and_capital_allocation():
    result = analyse_fundamental_snapshot(sample_snapshot())
    assert result["scoring"]["component_scores"]["governance"] is None
    assert result["scoring"]["component_scores"]["capital_allocation"] is None
    assert result["scoring"]["scoring_status"] == "PROTOTYPE_NOT_VALIDATED"
    assert result["sector_valuation"]["sector_model"] == "general"
    assert "primary_methods" in result["sector_valuation"]["valuation_framework"]


def test_financial_institution_does_not_use_generic_leverage_or_cashflow_scores():
    result = score_fundamentals({
        "sector": "Financial Services", "industry": "Banks - Regional",
        "revenue_cagr_3y": 0.2, "pat_cagr_3y": 0.2, "roe": 0.2,
        "operating_margin": 0.5, "debt_to_equity": 5, "interest_coverage": 0.5,
        "cfo_to_pat": 0.1, "free_cash_flow_latest": -100,
        "trailing_pe": 10, "price_to_book": 1.2,
    })
    assert result["component_scores"]["financial_health"] is None
    assert result["component_scores"]["cash_flow_quality"] is None
    assert result["overall_score"] is None


def test_snapshot_writer_uses_versioned_filename_and_strict_json(tmp_path):
    import json

    from nse_equity_research.fundamental.ingestion import save_fundamental_snapshot

    snapshot = sample_snapshot()
    snapshot["statements"]["income_annual"][0]["value"] = float("nan")
    path = save_fundamental_snapshot(snapshot, tmp_path)
    assert "20261209" in path.name
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["statements"]["income_annual"][0]["value"] is None
