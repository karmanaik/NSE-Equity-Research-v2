import pytest

from nse_equity_research.technical.portfolio import aggregate_independent_sleeves


def test_aggregates_independent_sleeves_and_exposure():
    results = {
        "AAA.NS": {
            "initial_capital_inr": 1000,
            "equity_curve": [
                {"date": "2024-01-01", "equity": 1000, "gross_exposure_inr": 500},
                {"date": "2024-01-02", "equity": 1100, "gross_exposure_inr": 0},
            ],
        },
        "BBB.NS": {
            "initial_capital_inr": 2000,
            "equity_curve": [
                {"date": "2024-01-02", "equity": 2000, "gross_exposure_inr": 1000},
                {"date": "2024-01-03", "equity": 1800, "gross_exposure_inr": 0},
            ],
        },
    }
    result = aggregate_independent_sleeves(results)
    metrics = result["metrics"]
    assert metrics["initial_capital_inr"] == 3000
    assert metrics["ending_equity_inr"] == 2900
    assert metrics["peak_gross_exposure_inr"] == 1000
    assert metrics["peak_exposure_pct_of_initial_capital"] == pytest.approx(33.3333, abs=0.001)
    assert metrics["max_drawdown_pct"] < 0


def test_rejects_empty_and_duplicate_dates():
    with pytest.raises(ValueError):
        aggregate_independent_sleeves({})
    with pytest.raises(ValueError, match="duplicate"):
        aggregate_independent_sleeves({"AAA": {
            "initial_capital_inr": 1000,
            "equity_curve": [
                {"date": "2024-01-01", "equity": 1000},
                {"date": "2024-01-01", "equity": 1000},
            ],
        }})
