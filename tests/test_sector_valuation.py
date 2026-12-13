from nse_equity_research.fundamental.sector_valuation import assess_sector_valuation


def test_bank_valuation_prefers_pb_and_blocks_ev_ebitda():
    result = assess_sector_valuation(
        {"sector": "Financial Services", "industry": "Banks - Regional"},
        {},
        {"available_metrics": {"roe": 0.14, "roa": 0.012}},
        {"metrics": {"pe": {"status": "PROVIDER_REPORTED_UNVERIFIED"}, "pb": {"status": "UNAVAILABLE"}, "ev_ebitda": {"status": "NOT_APPLICABLE_FINANCIAL_SECTOR"}}},
    )
    assert result["sector_model"] == "bank"
    assert "P/B with sustainable ROE" in result["valuation_framework"]["primary_methods"][0]
    assert result["metric_applicability"]["ev_ebitda"] == "NOT_APPLICABLE_FINANCIAL_BUSINESS_MODEL"
    assert result["observed_metric_status"]["pb"] == "UNAVAILABLE"


def test_nbfc_and_insurance_have_specialist_frameworks():
    nbfc = assess_sector_valuation({"sector": "Financial Services", "industry": "Consumer Finance"})
    insurance = assess_sector_valuation({"sector": "Financial Services", "industry": "Insurance - Life"})
    assert nbfc["sector_model"] == "nbfc"
    assert "asset-liability maturity profile" in nbfc["specialist_inputs_required_for_deeper_analysis"]
    assert insurance["sector_model"] == "insurance"
    assert insurance["metric_applicability"]["pb"] == "PRIMARY_LENS_WITH_EMBEDDED_VALUE_CAVEAT"


def test_non_financial_sector_methods_are_differentiated():
    it = assess_sector_valuation({"sector": "Technology", "industry": "IT Services"})
    pharma = assess_sector_valuation({"sector": "Healthcare", "industry": "Pharmaceuticals"})
    fmcg = assess_sector_valuation({"sector": "Consumer Defensive", "industry": "Packaged Foods"})
    capital = assess_sector_valuation({"sector": "Industrials", "industry": "Capital Goods"})
    manufacturing = assess_sector_valuation({"sector": "Industrials", "industry": "Steel"})
    assert "EV/EBITDA with verified enterprise-value inputs" in it["valuation_framework"]["primary_methods"]
    assert any("patent" in x.lower() for x in pharma["specialist_inputs_required_for_deeper_analysis"])
    assert any("Volume growth" == x for x in fmcg["specialist_inputs_required_for_deeper_analysis"])
    assert any("order book" == x for x in capital["specialist_inputs_required_for_deeper_analysis"])
    assert any("Capacity utilisation" == x for x in manufacturing["specialist_inputs_required_for_deeper_analysis"])


def test_unknown_sector_does_not_claim_specialist_coverage_or_fair_value():
    result = assess_sector_valuation({"sector": "Unknown", "industry": "Unknown"})
    assert result["status"] == "GENERAL_FRAMEWORK_ONLY"
    assert result["sector_proxy_coverage_pct"] == 0.0
    assert "not a fair-value estimate" in result["disclaimer"]
