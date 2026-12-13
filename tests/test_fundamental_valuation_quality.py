from nse_equity_research.fundamental.valuation_quality import assess_valuation_reliability


def test_negative_and_zero_earnings_withhold_pe():
    negative = assess_valuation_reliability({"pat_latest": -10}, {"trailingPE": 8})
    zero = assess_valuation_reliability({"pat_latest": 0}, {"trailingPE": 8})
    assert negative["metrics"]["pe"]["status"] == "NOT_MEANINGFUL_NEGATIVE_EARNINGS"
    assert zero["metrics"]["pe"]["status"] == "NOT_MEANINGFUL_ZERO_EARNINGS"
    assert negative["metrics"]["pe"]["value"] is None


def test_negative_and_zero_equity_withhold_pb():
    negative = assess_valuation_reliability({"equity_latest": -20}, {"priceToBook": 1.2})
    zero = assess_valuation_reliability({"equity_latest": 0}, {"priceToBook": 1.2})
    assert negative["metrics"]["pb"]["status"] == "NOT_MEANINGFUL_NEGATIVE_BOOK_VALUE"
    assert zero["metrics"]["pb"]["status"] == "NOT_MEANINGFUL_ZERO_BOOK_VALUE"


def test_financial_sector_ev_ebitda_is_not_applicable():
    result = assess_valuation_reliability(
        {"sector": "Financial Services", "ebitda_latest": 100},
        {"sector": "Financial Services", "enterpriseToEbitda": 8},
    )
    assert result["metrics"]["ev_ebitda"]["status"] == "NOT_APPLICABLE_FINANCIAL_SECTOR"
    assert result["metrics"]["ev_ebitda"]["value"] is None


def test_unknown_units_withhold_cross_statement_ev_ebitda():
    result = assess_valuation_reliability(
        {"currency": "INR", "ebitda_latest": 100},
        {"currency": "INR", "enterpriseToEbitda": 8},
    )
    assert result["metrics"]["ev_ebitda"]["status"] == "WITHHELD_UNIT_OR_CURRENCY_UNVERIFIED"
    assert result["unit_compatibility"]["compatible"] is False


def test_currency_mismatch_withholds_ev_ebitda():
    result = assess_valuation_reliability(
        {"currency": "INR", "ebitda_latest": 100, "statement_unit": "absolute"},
        {"currency": "USD", "market_value_unit": "absolute", "enterpriseToEbitda": 8},
    )
    assert result["metrics"]["ev_ebitda"]["status"] == "WITHHELD_UNIT_OR_CURRENCY_UNVERIFIED"


def test_explicit_units_and_currency_allow_provider_multiple():
    result = assess_valuation_reliability(
        {"currency": "INR", "ebitda_latest": 100, "statement_unit": "absolute"},
        {"currency": "INR", "market_value_unit": "absolute", "enterpriseToEbitda": 8},
    )
    assert result["metrics"]["ev_ebitda"]["value"] == 8
    assert result["metrics"]["ev_ebitda"]["status"] == "PROVIDER_REPORTED_UNIT_CHECKED"


def test_ttm_denominator_requires_explicit_four_quarter_basis():
    ttm = assess_valuation_reliability({"ebitda_latest": 90, "ebitda_ttm": 100,
                                        "ebitda_ttm_basis": "four_discrete_consecutive_quarters"})
    annual = assess_valuation_reliability({"ebitda_latest": 90, "ebitda_ttm": 100,
                                           "ebitda_ttm_basis": "quarterly_ambiguous"})
    assert ttm["denominator_selection"]["ebitda"]["basis"] == "TTM"
    assert annual["denominator_selection"]["ebitda"]["basis"] == "ANNUAL"
    assert annual["denominator_selection"]["ebitda"]["value"] == 90


def test_missing_data_is_not_replaced_with_zero_and_coverage_is_explicit():
    result = assess_valuation_reliability({}, {})
    assert all(item["value"] is None for item in result["metrics"].values())
    assert result["coverage"] == {"available_metrics": 0, "total_metrics": 3, "ratio": 0.0}
    assert result["overall_status"] == "INSUFFICIENT_DATA"
