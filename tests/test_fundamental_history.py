import pandas as pd

from nse_equity_research.fundamental.history import (
    build_annual_fundamental_history,
    summarize_dividend_events,
    summarize_valuation_observations,
)


def _annual_facts():
    rows = []
    years = ["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"]
    values = {
        "Total Revenue": [100, 120, 144, 172.8],
        "Net Income": [10, 12, 15, 18],
        "Basic EPS": [5, 6, 7, 8],
        "Gross Profit": [40, 48, 58, 69],
        "Operating Income": [15, 18, 22, 26],
        "Stockholders Equity": [50, 60, 70, 80],
        "Total Assets": [100, 110, 120, 130],
        "Total Debt": [30, 25, 20, 10],
        "Cash And Cash Equivalents": [5, 6, 7, 8],
        "Operating Cash Flow": [12, 15, 18, 24],
        "Free Cash Flow": [5, 7, 9, 12],
        "EBITDA": [20, 24, 29, 35],
    }
    for metric, series in values.items():
        for period, value in zip(years, series):
            rows.append({"metric": metric, "period_end": period, "value": value,
                         "period_basis": "annual", "statement_type": "income_annual",
                         "statement_basis": "unknown"})
    return pd.DataFrame(rows)


def test_builds_annual_trends_growth_and_margin_stability():
    result = build_annual_fundamental_history(_annual_facts())
    group = result["statement_basis_groups"]["unknown"]
    assert result["status"] == "CALCULATED"
    assert group["periods_available"] == 4
    assert group["metric_trends"]["revenue"]["direction"] == "INCREASING"
    assert group["metric_trends"]["revenue"]["cagr"] > 0
    assert group["metric_trends"]["net_debt"]["latest"] == 2
    assert group["margin_stability"]["net_margin"]["observations"] == 4


def test_statement_bases_are_not_combined():
    facts = _annual_facts()
    standalone = facts.copy()
    standalone["statement_basis"] = "standalone"
    result = build_annual_fundamental_history(pd.concat([facts, standalone], ignore_index=True))
    assert result["basis_groups_not_combined"] is True
    assert set(result["statement_basis_groups"]) == {"unknown", "standalone"}


def test_quarterly_facts_are_not_mixed_into_annual_history():
    facts = _annual_facts()
    quarterly = facts.iloc[[0]].copy()
    quarterly["period_basis"] = "quarterly"
    quarterly["statement_type"] = "income_quarterly"
    result = build_annual_fundamental_history(pd.concat([facts, quarterly], ignore_index=True))
    assert result["statement_basis_groups"]["unknown"]["periods_available"] == 4


def test_missing_or_empty_facts_report_insufficient_data():
    assert build_annual_fundamental_history(pd.DataFrame())["status"] == "INSUFFICIENT_DATA"


def test_dividend_events_are_summarized_without_claiming_no_dividend():
    events = pd.DataFrame({"ex_date": ["2023-05-01", "2023-09-01", "2024-06-01"],
                           "cash_amount": [2.0, 3.0, 4.0], "action_type": ["DIVIDEND"] * 3})
    result = summarize_dividend_events(events)
    assert result["status"] == "EVENTS_OBSERVED"
    assert result["annual_observations"][0]["provider_event_amount_sum"] == 5.0
    assert "not proof of no dividend" in " ".join(result["limitations"])


def test_dividend_empty_history_is_not_interpreted_as_zero_payout():
    result = summarize_dividend_events(pd.DataFrame())
    assert result["status"] == "NO_EVENTS_OBSERVED"


def test_valuation_observation_percentiles_require_minimum_history():
    snapshots = [{"retrieved_at_utc": f"2026-{month:02d}-01T00:00:00+00:00",
                  "info": {"trailingPE": 10 + month, "priceToBook": 2 + month / 10}}
                 for month in range(1, 7)]
    result = summarize_valuation_observations(snapshots)
    assert result["historical_percentiles"]["trailing_pe"] is None


def test_valuation_observation_percentiles_calculate_after_monthly_history():
    snapshots = [{"retrieved_at_utc": f"{year}-{month:02d}-15T00:00:00+00:00",
                  "info": {"trailingPE": 10 + month, "priceToBook": 1 + month / 10}}
                 for year in (2025, 2026) for month in range(1, 13)]
    result = summarize_valuation_observations(snapshots)
    assert result["observation_months"] == 24
    assert result["historical_percentiles"]["trailing_pe"] is not None
    assert 0 <= result["historical_percentiles"]["trailing_pe"] <= 1
