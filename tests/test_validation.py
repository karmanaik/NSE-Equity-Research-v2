import numpy as np
import pandas as pd
import pytest

from nse_equity_research.technical.validation import (
    BacktestParameters,
    buy_and_hold_metrics,
    chronological_split,
    expanding_walk_forward,
    run_parameter_sensitivity,
    run_train_test_validation,
    run_walk_forward_validation,
    validate_ohlc,
)


def sample_prices(n=120):
    idx = pd.bdate_range("2023-01-02", periods=n)
    close = np.linspace(100, 160, n)
    return pd.DataFrame({"Open": close, "High": close + 2, "Low": close - 2,
                         "Close": close, "atr_14": 2.0}, index=idx)


def test_ohlc_validation_accepts_valid_frame_and_detects_bad_candle():
    frame = sample_prices(5)
    assert validate_ohlc(frame)["valid"] is True
    frame.iloc[2, frame.columns.get_loc("High")] = 1
    result = validate_ohlc(frame)
    assert result["valid"] is False
    assert result["high_below_low_rows"] == 1


def test_buy_and_hold_metrics_calculated():
    close = pd.Series([100, 110, 105], index=pd.bdate_range("2024-01-01", periods=3))
    result = buy_and_hold_metrics(close, 10_000)
    assert result["total_return_pct"] == 5.0
    assert result["ending_value_inr"] == 10_500


def test_chronological_split_and_walk_forward_are_ordered():
    idx = sample_prices(100).index
    train_end, test_start = chronological_split(idx, 0.7)
    assert train_end < test_start
    folds = expanding_walk_forward(idx, min_train_fraction=0.5, test_fraction=0.1)
    assert len(folds) == 5
    assert pd.Timestamp(folds[0]["train_end"]) < pd.Timestamp(folds[0]["test_start"])
    assert folds[0]["test_end"] < folds[1]["test_start"]


def test_train_test_runs_independent_segments():
    frame = sample_prices(100)
    signals = pd.Series(False, index=frame.index)
    signals.iloc[75] = True
    result = run_train_test_validation(frame, signals, train_fraction=0.7,
                                       parameters=BacktestParameters(fee_bps_per_side=0, slippage_bps_per_side=0))
    assert result["train_period"]["end"] < result["test_period"]["start"]
    assert result["test"]["trade_count"] == 1
    assert result["train"]["trade_count"] == 0


def test_parameter_sensitivity_returns_grid():
    frame = sample_prices(30)
    signals = pd.Series(False, index=frame.index)
    result = run_parameter_sensitivity(frame, signals, atr_multiples=(1.5, 2.0),
                                       target_r_multiples=(2.0, 3.0))
    assert len(result) == 4
    assert set(result["atr_multiple"]) == {1.5, 2.0}


def test_invalid_split_fraction_rejected():
    with pytest.raises(ValueError):
        chronological_split(sample_prices(30).index, 1.0)


def test_walk_forward_validation_runs_sequential_folds():
    frame = sample_prices(100)
    signals = pd.Series(False, index=frame.index)
    signals.iloc[55] = True
    signals.iloc[65] = True
    result = run_walk_forward_validation(frame, signals, min_train_fraction=0.5,
                                         test_fraction=0.1, max_folds=3,
                                         parameters=BacktestParameters(fee_bps_per_side=0, slippage_bps_per_side=0))
    assert result["fold_count"] == 3
    assert result["folds"][0]["test_end"] < result["folds"][1]["test_start"]


def test_cost_sensitivity_reports_predeclared_cost_scenarios():
    from nse_equity_research.technical.validation import run_cost_sensitivity

    frame = sample_prices(40)
    signals = pd.Series(False, index=frame.index)
    signals.iloc[5] = True
    result = run_cost_sensitivity(frame, signals, cost_scenarios=((0, 0), (10, 10)))
    assert len(result) == 2
    assert list(result["fee_bps_per_side"]) == [0.0, 10.0]
    assert result.iloc[1]["total_return_pct"] <= result.iloc[0]["total_return_pct"]


def test_walk_forward_stability_summary_is_descriptive_and_counts_trades():
    from nse_equity_research.technical.validation import summarize_walk_forward_stability

    result = summarize_walk_forward_stability({"folds": [
        {"metrics": {"total_return_pct": 2.0, "trade_count": 3}},
        {"metrics": {"total_return_pct": -1.0, "trade_count": 2}},
        {"metrics": {"total_return_pct": 1.0, "trade_count": 1}},
    ]})
    assert result["median_fold_return_pct"] == 1.0
    assert result["positive_fold_pct"] == 66.67
    assert result["total_test_trades"] == 6


def test_walk_forward_stability_handles_empty_folds():
    from nse_equity_research.technical.validation import summarize_walk_forward_stability

    result = summarize_walk_forward_stability({"folds": []})
    assert result["status"] == "INSUFFICIENT_FOLD_RESULTS"


def test_benchmark_comparison_aligns_exact_common_sessions_and_rebases():
    from nse_equity_research.technical.validation import (
        align_benchmark_to_strategy,
        compare_with_benchmark,
    )

    dates = pd.bdate_range("2024-01-01", periods=4)
    strategy = {
        "metrics": {"total_return_pct": 25.0},
        "equity_curve": [
            {"date": str(dates[0]), "equity": 100_000},
            {"date": str(dates[1]), "equity": 105_000},
            {"date": str(dates[2]), "equity": 110_000},
            {"date": str(dates[3]), "equity": 125_000},
        ],
    }
    benchmark = pd.Series([200, 210, 220], index=[dates[1], dates[2], dates[3]])
    aligned = align_benchmark_to_strategy(strategy, benchmark)
    assert aligned["status"] == "ALIGNED"
    assert aligned["common_observations"] == 3
    assert aligned["start_date"] == str(dates[1].date())
    assert aligned["strategy_total_return_pct_aligned"] == 19.0476
    assert aligned["benchmark_total_return_pct_aligned"] == 10.0

    comparison = compare_with_benchmark(strategy, benchmark)
    assert comparison["benchmark_basis"] == "price_only_close_to_close"
    assert comparison["alignment"]["status"] == "ALIGNED"
    assert "not a total-return index" in comparison["comparison_note"]


def test_benchmark_alignment_does_not_forward_fill_or_interpolate():
    from nse_equity_research.technical.validation import align_benchmark_to_strategy

    dates = pd.bdate_range("2024-01-01", periods=3)
    strategy = {"equity_curve": [
        {"date": str(date), "equity": 100_000 + i * 1_000}
        for i, date in enumerate(dates)
    ]}
    benchmark = pd.Series([100.0], index=[dates[1]])
    result = align_benchmark_to_strategy(strategy, benchmark)
    assert result["status"] == "UNAVAILABLE"
    assert result["reason"] == "fewer_than_two_common_sessions"
    assert result["common_observations"] == 1


def test_benchmark_alignment_handles_missing_or_invalid_strategy_curve():
    from nse_equity_research.technical.validation import align_benchmark_to_strategy

    benchmark = pd.Series([100.0, 101.0], index=pd.bdate_range("2024-01-01", periods=2))
    assert align_benchmark_to_strategy({}, benchmark)["reason"] == "strategy_equity_curve_missing"
    invalid = {"equity_curve": [{"date": "2024-01-01", "value": 100}]}
    assert align_benchmark_to_strategy(invalid, benchmark)["reason"] == "strategy_equity_curve_schema_invalid"
