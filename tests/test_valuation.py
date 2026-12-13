from nse_equity_research.fundamental.valuation import (
    DCFScenario,
    calculate_valuation,
    classify_quality_vs_valuation,
    dcf_equity_value_per_share,
)


def test_dcf_calculates_positive_equity_value_per_share():
    result = dcf_equity_value_per_share(
        free_cash_flow=100.0,
        net_debt=100.0,
        shares_outstanding=10.0,
        scenario=DCFScenario("base", 0.08, 0.11, 0.04),
    )
    assert result["status"] == "CALCULATED"
    assert result["value_per_share"] > 0
    assert result["enterprise_value"] > result["present_value_forecast_fcf"]


def test_dcf_rejects_discount_rate_not_above_terminal_growth():
    result = dcf_equity_value_per_share(
        100, 0, 10, DCFScenario("bad", 0.05, 0.04, 0.04)
    )
    assert result["status"] == "UNAVAILABLE"


def test_dcf_rejects_non_positive_fcf_and_share_count():
    scenario = DCFScenario("base", 0.08, 0.11, 0.04)
    assert dcf_equity_value_per_share(0, 0, 10, scenario)["status"] == "UNAVAILABLE"
    assert dcf_equity_value_per_share(100, 0, 0, scenario)["status"] == "UNAVAILABLE"


def test_valuation_keeps_missing_data_missing_and_explains_history_gaps():
    result = calculate_valuation({"free_cash_flow_latest": None, "net_debt": None}, {})
    assert result["ev_to_ebitda"] is None
    assert result["dcf_scenarios"] == {}
    assert result["historical_valuation_percentiles"] is None
    assert "Positive latest annual" in result["dcf_unavailable_reason"]


def test_valuation_calculates_multiples_and_scenarios_when_inputs_exist():
    result = calculate_valuation(
        {"free_cash_flow_latest": 100, "net_debt": 50, "ebitda_latest": 200},
        {"marketCap": 1000, "enterpriseValue": 1050, "sharesOutstanding": 100,
         "currentPrice": 12, "trailingPE": 15, "priceToBook": 2},
    )
    assert result["ev_to_ebitda"] == 5.25
    assert result["price_to_free_cash_flow"] == 10
    assert set(result["dcf_scenarios"]) == {"conservative", "base", "optimistic"}
    assert result["margin_of_safety_vs_current_price"]["base"] is not None


def test_quality_valuation_matrix_withholds_when_inputs_missing():
    result = classify_quality_vs_valuation(None, {})
    assert result["classification"] == "INSUFFICIENT_DATA"


def test_quality_valuation_matrix_is_descriptive_not_a_trade_signal():
    valuation = {"dcf_scenarios": {"base": {"value_per_share": 150}},
                 "margin_of_safety_vs_current_price": {"base": 0.3}}
    result = classify_quality_vs_valuation(80, valuation)
    assert result["classification"] == "HIGHER_QUALITY_POTENTIALLY_UNDERVALUED"
    assert result["status"] == "DESCRIPTIVE_RESEARCH_MATRIX_NOT_INVESTMENT_ADVICE"
