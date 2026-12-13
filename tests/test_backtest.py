import pandas as pd
import pytest

from nse_equity_research.technical.backtest import run_long_only_backtest


def bars(rows):
    idx = pd.date_range("2024-01-01", periods=len(rows), freq="B")
    return pd.DataFrame(rows, index=idx, columns=["Open", "High", "Low", "Close", "atr_14"])


def test_signal_executes_next_session_open_and_target_exit():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [103, 110, 102, 109, 2],
        [109, 110, 108, 109, 2],
    ])
    signals = pd.Series([True, False, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0, slippage_bps_per_side=0)
    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade["entry_date"] == str(frame.index[1])
    assert trade["entry_price"] == 100
    assert trade["exit_reason"] == "target"
    assert trade["exit_price"] == 108
    assert trade["net_pnl_inr"] > 0


def test_stop_wins_when_stop_and_target_hit_same_daily_bar():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 101, 99, 100, 2],
        [100, 110, 90, 100, 2],
    ])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0, slippage_bps_per_side=0)
    assert result["trades"][0]["exit_reason"] == "stop"
    assert result["trades"][0]["exit_price"] == 96


def test_gap_stop_fills_at_open_not_stop():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 101, 98, 99, 2],
        [90, 92, 89, 91, 2],
    ])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0, slippage_bps_per_side=0)
    assert result["trades"][0]["exit_reason"] == "gap_stop"
    assert result["trades"][0]["exit_price"] == 90


def test_no_lookahead_no_entry_on_signal_day():
    frame = bars([[100, 101, 99, 100, 2]])
    signals = pd.Series([True], index=frame.index)
    result = run_long_only_backtest(frame, signals)
    assert result["trades"] == []


def test_invalid_inputs_rejected():
    frame = bars([[100, 101, 99, 100, 2]])
    with pytest.raises(ValueError):
        run_long_only_backtest(frame, pd.Series([False], index=frame.index), risk_fraction=0)


def test_entry_uses_signal_day_atr_even_if_entry_day_atr_is_missing():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, float("nan")],
        [103, 110, 102, 109, 2],
    ])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0, slippage_bps_per_side=0)
    assert len(result["trades"]) == 1
    assert result["trades"][0]["entry_date"] == str(frame.index[1])


def test_backtest_rejects_duplicate_price_timestamps():
    frame = bars([[100, 101, 99, 100, 2], [100, 101, 99, 100, 2]])
    frame.index = [frame.index[0], frame.index[0]]
    signals = pd.Series([False, False], index=frame.index)
    with pytest.raises(ValueError, match="duplicate timestamps"):
        run_long_only_backtest(frame, signals)


def test_trade_report_includes_net_r_multiple():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [103, 110, 102, 109, 2],
    ])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0, slippage_bps_per_side=0)
    trade = result["trades"][0]
    assert trade["initial_risk_inr"] > 0
    assert trade["net_r_multiple"] > 0


def test_dividend_cash_is_credited_once_on_ex_date():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [100, 110, 99, 109, 2],
    ])
    actions = pd.DataFrame([{
        "ex_date": frame.index[2].date().isoformat(), "action_type": "DIVIDEND", "cash_amount": 2.0,
    }])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0,
                                    slippage_bps_per_side=0, corporate_actions=actions)
    trade = result["trades"][0]
    assert trade["dividend_income_inr"] == 500.0
    assert trade["gross_pnl_inr"] == 2000.0
    assert trade["net_pnl_inr"] == 2500.0
    assert result["metrics"]["net_profit_inr"] == 2500.0


def test_split_changes_quantity_only_for_unadjusted_price_basis():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [50, 55, 49, 54, 2],
    ])
    actions = pd.DataFrame([{
        "ex_date": frame.index[2].date().isoformat(), "action_type": "SPLIT", "split_ratio": 2.0,
    }])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0,
                                    slippage_bps_per_side=0, corporate_actions=actions,
                                    price_basis="unadjusted")
    trade = result["trades"][0]
    assert trade["quantity"] == 500
    assert trade["entry_price"] == 50
    assert trade["stop_price"] == 48
    assert trade["target_price"] == 54
    assert trade["gross_pnl_inr"] == 2000


def test_india_cost_model_is_included_in_trade_net_pnl():
    from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [103, 110, 102, 109, 2],
    ])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, slippage_bps_per_side=0,
                                    india_cost_model=IndiaDeliveryCostModel())
    trade = result["trades"][0]
    assert trade["entry_cost_breakdown"]["side"] == "BUY"
    assert trade["exit_cost_breakdown"]["side"] == "SELL"
    assert trade["fees_inr"] > 0
    assert trade["net_pnl_inr"] < trade["gross_pnl_inr"]


def test_liquidity_participation_caps_entry_quantity():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [103, 110, 102, 109, 2],
    ])
    frame["Volume"] = [1_000, 100_000, 100_000]
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0,
                                    slippage_bps_per_side=0, max_participation_rate=0.01)
    assert result["trades"][0]["quantity"] == 10


def test_liquidity_cap_requires_volume():
    frame = bars([[100, 101, 99, 100, 2]])
    signals = pd.Series([False], index=frame.index)
    with pytest.raises(ValueError, match="Volume is required"):
        run_long_only_backtest(frame, signals, max_participation_rate=0.01)


def test_total_return_adjusted_prices_do_not_double_count_cash_dividend():
    frame = bars([
        [100, 101, 99, 100, 2],
        [100, 103, 100, 102, 2],
        [100, 110, 99, 109, 2],
    ])
    actions = pd.DataFrame([{
        "ex_date": frame.index[2].date().isoformat(), "action_type": "DIVIDEND", "cash_amount": 2.0,
    }])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0,
                                    slippage_bps_per_side=0, corporate_actions=actions,
                                    price_basis="total_return_adjusted")
    assert result["trades"][0]["dividend_income_inr"] == 0
    assert result["trades"][0]["net_pnl_inr"] == result["trades"][0]["gross_pnl_inr"]


def test_split_adjusted_price_basis_does_not_double_adjust_split():
    frame = bars([
        [50, 51, 49, 50, 2],
        [50, 53, 50, 52, 2],
        [53, 58, 52, 57, 2],
    ])
    actions = pd.DataFrame([{
        "ex_date": frame.index[2].date().isoformat(), "action_type": "SPLIT", "split_ratio": 2.0,
    }])
    signals = pd.Series([True, False, False], index=frame.index)
    result = run_long_only_backtest(frame, signals, fee_bps_per_side=0,
                                    slippage_bps_per_side=0, corporate_actions=actions,
                                    price_basis="split_adjusted")
    trade = result["trades"][0]
    assert trade["quantity"] == 250
    assert trade["entry_price"] == 50
    assert trade["exit_reason"] == "target"
