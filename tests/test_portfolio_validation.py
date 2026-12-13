import numpy as np
import pandas as pd
import pytest

from nse_equity_research.technical.portfolio_validation import (
    build_strategy_signal_series,
    classify_market_regime,
    compare_fixed_portfolio_strategies,
    make_expanding_test_windows,
    run_portfolio_walk_forward,
    summarize_returns_by_regime,
)


def _indicator_frame(n=8):
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    return pd.DataFrame({
        "Close": [110.0] * n, "Low": [108.0] * n,
        "sma_20": [105.0] * n, "sma_50": [100.0] * n,
        "sma_200": [90.0] * n, "rsi_14": [60.0] * n,
        "adx_14": [25.0] * n, "relative_volume_20": [1.6] * n,
        "prior_20d_high": [109.0] * n, "prior_20d_low": [95.0] * n,
        "return_63d_pct": [12.0] * n, "return_126d_pct": [20.0] * n,
        "bb_width_percentile_126": [15.0] * n,
    }, index=idx)


def _instrument(n=40):
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    prices = pd.DataFrame({
        "Open": 100.0, "High": 101.0, "Low": 99.0,
        "Close": 100.0, "Volume": 100_000, "atr_14": 2.0,
    }, index=idx)
    return {"AAA.NS": {"prices": prices, "signals": pd.Series(False, index=idx),
                        "sector": "test"}}


def test_build_momentum_signal_matches_existing_rule_thresholds():
    signals = build_strategy_signal_series(_indicator_frame(), strategy="momentum_breakout")
    assert signals.all()
    frame = _indicator_frame()
    frame.loc[frame.index[-1], "rsi_14"] = np.nan
    signals = build_strategy_signal_series(frame, strategy="momentum_breakout")
    assert not signals.iloc[-1]


def test_relative_strength_requires_benchmark():
    frame = _indicator_frame()
    no_benchmark = build_strategy_signal_series(frame, strategy="relative_strength_leader")
    assert not no_benchmark.any()
    benchmark = pd.Series(np.linspace(100, 110, len(frame)), index=frame.index)
    with_benchmark = build_strategy_signal_series(
        frame, strategy="relative_strength_leader", benchmark_close=benchmark
    )
    assert with_benchmark.dtype == bool


def test_unknown_strategy_rejected():
    with pytest.raises(ValueError, match="Unknown strategy"):
        build_strategy_signal_series(_indicator_frame(), strategy="magic")


def test_market_regime_uses_sma_and_prior_slope():
    idx = pd.date_range("2020-01-01", periods=12, freq="B")
    close = pd.Series([10, 11, 12, 13, 14, 15, 16, 15, 14, 13, 12, 11], index=idx)
    regimes = classify_market_regime(close, sma_window=3, slope_lookback=2)
    assert "bull" in set(regimes["regime"])
    assert "bear" in set(regimes["regime"])
    assert regimes.iloc[0]["regime"] == "unclassified"


def test_regime_summary_reports_observations():
    idx = pd.date_range("2020-01-01", periods=12, freq="B")
    benchmark = pd.Series(np.arange(10, 22, dtype=float), index=idx)
    equity = pd.DataFrame({"date": idx.astype(str),
                           "portfolio_equity_inr": np.linspace(1000, 1100, len(idx))})
    summary = summarize_returns_by_regime(equity, benchmark, sma_window=3, slope_lookback=2)
    assert sum(row["observations"] for row in summary.values()) <= len(idx) - 1
    assert any(row["observations"] > 0 for row in summary.values())


def test_expanding_test_windows_are_sequential_and_non_overlapping():
    dates = pd.date_range("2020-01-01", periods=40, freq="B")
    windows = make_expanding_test_windows(dates, n_folds=4, min_history_fraction=0.5)
    assert len(windows) == 4
    assert windows[0][0] > dates[19]
    assert all(windows[i][1] < windows[i + 1][0] for i in range(3))


def test_walk_forward_runs_fixed_signals_without_parameter_fitting():
    instruments = _instrument()
    result = run_portfolio_walk_forward(
        instruments, n_folds=3, min_history_fraction=0.4,
        backtest_kwargs={"max_participation_rate": None, "max_drawdown_halt_pct": None},
    )
    assert result["status"] == "COMPLETED"
    assert result["fold_count"] == 3
    assert result["parameter_fitting_performed"] is False


def test_walk_forward_rejects_too_few_dates():
    dates = pd.date_range("2024-01-01", periods=3)
    with pytest.raises(ValueError, match="not enough dates"):
        make_expanding_test_windows(dates, n_folds=3, min_history_fraction=0.5)


def test_fixed_strategy_comparison_keeps_each_strategy_separate():
    result = compare_fixed_portfolio_strategies(
        {"one": _instrument(), "two": _instrument()},
        backtest_kwargs={"max_participation_rate": None, "max_drawdown_halt_pct": None},
    )
    assert set(result["results"]) == {"one", "two"}
    assert result["parameter_optimisation_performed"] is False
    assert result["results"]["one"]["status"] == "COMPLETED"
