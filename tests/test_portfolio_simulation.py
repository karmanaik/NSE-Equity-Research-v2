import pandas as pd
import pytest

from nse_equity_research.technical.portfolio_simulation import run_shared_capital_backtest


def _instrument(prices, signals, sector="sector_a", actions=None):
    frame = pd.DataFrame(prices, index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]))
    frame["atr_14"] = 2.0
    frame["Volume"] = 100_000
    return {"prices": frame, "signals": pd.Series(signals, index=frame.index),
            "sector": sector, "corporate_actions": actions}


def _flat_prices():
    return {"Open": [100, 100, 100], "High": [101, 101, 101],
            "Low": [99, 99, 99], "Close": [100, 100, 100]}


def test_shared_cash_and_sector_cap_prevent_overallocation():
    instruments = {
        "AAA.NS": _instrument(_flat_prices(), [True, False, False], "bank"),
        "BBB.NS": _instrument(_flat_prices(), [True, False, False], "bank"),
    }
    result = run_shared_capital_backtest(
        instruments, initial_capital=10_000, max_positions=5,
        max_stock_exposure_fraction=0.8, max_sector_exposure_fraction=0.25,
        max_portfolio_open_risk_fraction=0.05, max_participation_rate=None,
        max_drawdown_halt_pct=None,
    )
    assert result["metrics"]["peak_open_positions"] == 1
    assert result["metrics"]["peak_gross_exposure_inr"] <= 2_500
    assert result["metrics"]["skipped_entries"]["sector_cap"] == 1
    assert result["metrics"]["ending_cash_inr"] < 10_000


def test_multiple_sectors_use_shared_cash_and_position_limit():
    instruments = {
        "AAA.NS": _instrument(_flat_prices(), [True, False, False], "bank"),
        "BBB.NS": _instrument(_flat_prices(), [True, False, False], "it"),
    }
    result = run_shared_capital_backtest(
        instruments, initial_capital=10_000, max_positions=2,
        max_stock_exposure_fraction=0.5, max_sector_exposure_fraction=0.5,
        max_portfolio_open_risk_fraction=0.05, max_participation_rate=None,
        max_drawdown_halt_pct=None,
    )
    assert result["metrics"]["peak_open_positions"] == 2
    assert result["metrics"]["ending_cash_inr"] >= 0
    assert 9_900 < result["metrics"]["ending_equity_inr"] < 10_000  # entry slippage is a real cost
    assert result["metrics"]["closed_trade_count"] == 0
    assert len(result["open_positions"]) == 2


def test_dividend_credit_for_held_position():
    actions = pd.DataFrame([{"ex_date": "2024-01-03", "action_type": "DIVIDEND",
                             "cash_amount": 1.0}])
    prices = _flat_prices()
    result = run_shared_capital_backtest(
        {"AAA.NS": _instrument(prices, [True, False, False], "bank", actions)},
        initial_capital=10_000, max_positions=1, max_stock_exposure_fraction=0.5,
        max_sector_exposure_fraction=0.5, max_portfolio_open_risk_fraction=0.05,
        max_participation_rate=None, max_drawdown_halt_pct=None,
    )
    assert result["open_positions"][0]["unrealised_pnl_before_exit_costs_inr"] > 0
    assert result["metrics"]["ending_equity_inr"] > 10_000


def test_benchmark_comparison_uses_aligned_dates():
    prices = _flat_prices()
    benchmark = pd.Series([100, 105, 110], index=pd.to_datetime(
        ["2024-01-01", "2024-01-02", "2024-01-03"]))
    result = run_shared_capital_backtest(
        {"AAA.NS": _instrument(prices, [False, False, False])},
        initial_capital=10_000, benchmark=benchmark,
        max_participation_rate=None, max_drawdown_halt_pct=None,
    )
    assert result["metrics"]["benchmark_total_return_pct"] == pytest.approx(10.0)
    assert result["metrics"]["benchmark_observations"] == 3


def test_rejects_duplicate_dates_and_invalid_limits():
    frame = pd.DataFrame(_flat_prices(), index=pd.to_datetime(
        ["2024-01-01", "2024-01-01", "2024-01-03"]))
    frame["atr_14"] = 2.0
    with pytest.raises(ValueError, match="duplicate"):
        run_shared_capital_backtest({"AAA": {"prices": frame, "signals": pd.Series(False, index=frame.index)}})
    with pytest.raises(ValueError, match="max_positions"):
        run_shared_capital_backtest({"AAA": _instrument(_flat_prices(), [False]*3)}, max_positions=0)
