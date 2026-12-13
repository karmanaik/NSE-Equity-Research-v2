"""Predeclared portfolio validation utilities.

These routines compare fixed rule sets and report out-of-sample diagnostics. They
never optimise parameters or select a winning strategy automatically.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from nse_equity_research.technical.portfolio_simulation import run_shared_capital_backtest

STRATEGY_NAMES = (
    "momentum_breakout",
    "trend_continuation",
    "volatility_contraction_breakout",
    "relative_strength_leader",
    "reversal_watch",
)


def build_strategy_signal_series(
    indicators: pd.DataFrame,
    *,
    strategy: str,
    benchmark_close: pd.Series | None = None,
) -> pd.Series:
    """Build causal close-of-day signals using the existing documented rules."""
    if strategy not in STRATEGY_NAMES:
        raise ValueError(f"Unknown strategy {strategy!r}; expected one of {STRATEGY_NAMES}")
    if indicators.empty:
        return pd.Series(dtype=bool, index=indicators.index, name=strategy)
    if indicators.index.has_duplicates:
        raise ValueError("indicator frame contains duplicate dates")

    frame = indicators.copy().sort_index()
    required = {
        "Close", "Low", "sma_20", "sma_50", "sma_200", "rsi_14", "adx_14",
        "relative_volume_20", "prior_20d_high", "prior_20d_low",
        "return_63d_pct", "return_126d_pct", "bb_width_percentile_126",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"indicator frame missing columns: {sorted(missing)}")

    close = pd.to_numeric(frame["Close"], errors="coerce")
    low = pd.to_numeric(frame["Low"], errors="coerce")
    sma20 = pd.to_numeric(frame["sma_20"], errors="coerce")
    sma50 = pd.to_numeric(frame["sma_50"], errors="coerce")
    sma200 = pd.to_numeric(frame["sma_200"], errors="coerce")
    rsi = pd.to_numeric(frame["rsi_14"], errors="coerce")
    adx = pd.to_numeric(frame["adx_14"], errors="coerce")
    relvol = pd.to_numeric(frame["relative_volume_20"], errors="coerce")
    prior_high = pd.to_numeric(frame["prior_20d_high"], errors="coerce")
    prior_low = pd.to_numeric(frame["prior_20d_low"], errors="coerce")

    if strategy == "momentum_breakout":
        signal = ((close > prior_high) & (close > sma50) & (sma50 > sma200)
                  & rsi.between(55, 75) & (adx > 20) & (relvol >= 1.5))
    elif strategy == "trend_continuation":
        near_average = pd.concat(
            [(close / sma20 - 1).abs(), (close / sma50 - 1).abs()], axis=1
        ).min(axis=1) <= 0.03
        signal = ((close > sma200) & (sma20 > sma50) & near_average & (relvol <= 1.2))
    elif strategy == "volatility_contraction_breakout":
        width_pct = pd.to_numeric(frame["bb_width_percentile_126"], errors="coerce")
        signal = (width_pct <= 20) & (close > prior_high) & (relvol >= 1.5)
    elif strategy == "relative_strength_leader":
        if benchmark_close is None:
            return pd.Series(False, index=frame.index, name=strategy, dtype=bool)
        bench = pd.to_numeric(pd.Series(benchmark_close), errors="coerce").copy()
        if bench.index.has_duplicates:
            raise ValueError("benchmark contains duplicate dates")
        bench.index = pd.to_datetime(bench.index)
        bench = bench.sort_index().reindex(frame.index)
        bench_return_63d = bench.pct_change(63) * 100
        return63 = pd.to_numeric(frame["return_63d_pct"], errors="coerce")
        return126 = pd.to_numeric(frame["return_126d_pct"], errors="coerce")
        signal = ((close > sma50) & (sma50 > sma200)
                  & (return63 > bench_return_63d) & (return126 > 0))
    else:  # reversal_watch
        prior_rsi = rsi.shift(1)
        signal = ((prior_rsi < 35) & (rsi > prior_rsi) & (close > low)
                  & (close >= prior_low))
    return signal.fillna(False).astype(bool).rename(strategy)


def classify_market_regime(
    benchmark_close: pd.Series,
    *,
    sma_window: int = 200,
    slope_lookback: int = 63,
) -> pd.DataFrame:
    """Classify benchmark regimes using only current and prior observations."""
    close = pd.to_numeric(pd.Series(benchmark_close), errors="coerce").copy()
    if close.index.has_duplicates:
        raise ValueError("benchmark contains duplicate dates")
    if sma_window < 2 or slope_lookback < 1:
        raise ValueError("regime windows must be positive (SMA >= 2)")
    close.index = pd.to_datetime(close.index)
    close = close.sort_index()
    sma = close.rolling(sma_window, min_periods=sma_window).mean()
    prior_sma = sma.shift(slope_lookback)
    slope = (sma / prior_sma - 1) * 100
    regime = pd.Series("unclassified", index=close.index, dtype="object")
    valid = close.notna() & sma.notna() & slope.notna()
    regime.loc[valid & (close > sma) & (slope > 0)] = "bull"
    regime.loc[valid & (close < sma) & (slope < 0)] = "bear"
    regime.loc[valid & regime.eq("unclassified")] = "sideways_transition"
    return pd.DataFrame({"benchmark_close": close, "benchmark_sma": sma,
                         "sma_slope_pct": slope, "regime": regime})


def summarize_returns_by_regime(
    equity_curve: pd.DataFrame,
    benchmark_close: pd.Series,
    *,
    sma_window: int = 200,
    slope_lookback: int = 63,
) -> dict[str, dict[str, Any]]:
    """Summarise daily portfolio returns within causal benchmark regimes."""
    if equity_curve.empty:
        return {}
    required = {"date", "portfolio_equity_inr"}
    if required - set(equity_curve.columns):
        raise ValueError(f"equity curve missing columns: {sorted(required - set(equity_curve.columns))}")
    curve = equity_curve.copy()
    curve.index = pd.to_datetime(curve["date"])
    if curve.index.has_duplicates:
        raise ValueError("equity curve contains duplicate dates")
    equity = pd.to_numeric(curve["portfolio_equity_inr"], errors="coerce").sort_index()
    daily = equity.pct_change()
    regimes = classify_market_regime(
        benchmark_close, sma_window=sma_window, slope_lookback=slope_lookback
    )["regime"].reindex(daily.index)
    output: dict[str, dict[str, Any]] = {}
    for label in ("bull", "bear", "sideways_transition", "unclassified"):
        values = daily[regimes.eq(label)].dropna()
        if values.empty:
            continue
        output[label] = {
            "observations": len(values),
            "mean_daily_return_pct": round(float(values.mean() * 100), 6),
            "compounded_return_pct": round(float(((1 + values).prod() - 1) * 100), 4),
            "daily_volatility_pct": round(float(values.std(ddof=1) * 100), 6)
            if len(values) > 1 else None,
            "worst_daily_return_pct": round(float(values.min() * 100), 6),
        }
    return output


def _slice_instruments(
    instruments: dict[str, dict[str, Any]], start: pd.Timestamp, end: pd.Timestamp
) -> dict[str, dict[str, Any]]:
    sliced: dict[str, dict[str, Any]] = {}
    for ticker, item in instruments.items():
        prices = pd.DataFrame(item["prices"]).copy()
        prices.index = pd.to_datetime(prices.index)
        prices = prices.loc[(prices.index >= start) & (prices.index <= end)]
        if prices.empty:
            continue
        signals = pd.Series(item["signals"]).copy()
        signals.index = pd.to_datetime(signals.index)
        signals = signals.loc[(signals.index >= start) & (signals.index <= end)]
        updated = dict(item)
        updated["prices"] = prices
        updated["signals"] = signals
        actions = item.get("corporate_actions")
        if actions is not None and not pd.DataFrame(actions).empty:
            action_frame = pd.DataFrame(actions).copy()
            ex_dates = pd.to_datetime(action_frame["ex_date"])
            updated["corporate_actions"] = action_frame.loc[
                (ex_dates >= start) & (ex_dates <= end)
            ]
        sliced[ticker] = updated
    return sliced


def make_expanding_test_windows(
    dates: pd.Index,
    *,
    n_folds: int = 4,
    min_history_fraction: float = 0.50,
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Create sequential non-overlapping test windows after a history warm-up."""
    index = pd.DatetimeIndex(pd.to_datetime(dates)).drop_duplicates().sort_values()
    if n_folds < 2:
        raise ValueError("n_folds must be at least 2")
    if not 0 < min_history_fraction < 1:
        raise ValueError("min_history_fraction must be between 0 and 1")
    warmup = int(len(index) * min_history_fraction)
    remaining = len(index) - warmup
    if warmup < 1 or remaining < n_folds:
        raise ValueError("not enough dates for requested walk-forward folds")
    chunks = np.array_split(index[warmup:], n_folds)
    return [(pd.Timestamp(chunk[0]), pd.Timestamp(chunk[-1])) for chunk in chunks if len(chunk)]


def run_portfolio_walk_forward(
    instruments: dict[str, dict[str, Any]],
    *,
    n_folds: int = 4,
    min_history_fraction: float = 0.50,
    benchmark: pd.Series | None = None,
    backtest_kwargs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate fixed signals on sequential unseen windows with capital reset per fold.

    The warm-up history is not used to fit or tune parameters. Signals must have
    been generated causally from data available at each signal close.
    """
    all_dates = pd.DatetimeIndex(sorted(set().union(*[
        set(pd.to_datetime(pd.DataFrame(item["prices"]).index))
        for item in instruments.values() if not pd.DataFrame(item["prices"]).empty
    ])))
    windows = make_expanding_test_windows(
        all_dates, n_folds=n_folds, min_history_fraction=min_history_fraction
    )
    kwargs = dict(backtest_kwargs or {})
    folds = []
    for fold_number, (start, end) in enumerate(windows, start=1):
        fold_instruments = _slice_instruments(instruments, start, end)
        if not fold_instruments:
            continue
        fold_benchmark = None
        if benchmark is not None:
            bench = pd.Series(benchmark).copy()
            bench.index = pd.to_datetime(bench.index)
            fold_benchmark = bench.loc[(bench.index >= start) & (bench.index <= end)]
        result = run_shared_capital_backtest(
            fold_instruments, benchmark=fold_benchmark, **kwargs
        )
        folds.append({"fold": fold_number, "test_start": str(start.date()),
                      "test_end": str(end.date()), "metrics": result["metrics"],
                      "trade_count": len(result["trades"]),
                      "open_positions_at_end": len(result["open_positions"])})
    returns = [fold["metrics"]["total_return_pct"] for fold in folds]
    trades = sum(fold["trade_count"] for fold in folds)
    return {
        "status": "COMPLETED" if folds else "INSUFFICIENT_RESULTS",
        "method": "sequential_non_overlapping_out_of_sample_windows_with_capital_reset",
        "parameter_fitting_performed": False,
        "fold_count": len(folds),
        "total_test_trades": int(trades),
        "profitable_fold_pct": round(float(np.mean(np.array(returns) > 0) * 100), 2)
        if returns else None,
        "median_fold_return_pct": round(float(np.median(returns)), 4) if returns else None,
        "worst_fold_return_pct": round(float(min(returns)), 4) if returns else None,
        "best_fold_return_pct": round(float(max(returns)), 4) if returns else None,
        "folds": folds,
        "warning": "Fold results are independent reset-capital diagnostics, not one continuous deployable portfolio. Open positions are marked at each fold end and are not forcibly liquidated.",
    }


def compare_fixed_portfolio_strategies(
    strategy_instruments: dict[str, dict[str, dict[str, Any]]],
    *,
    backtest_kwargs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare named fixed strategy portfolios under identical assumptions."""
    if not strategy_instruments:
        raise ValueError("At least one strategy portfolio is required")
    kwargs = dict(backtest_kwargs or {})
    results = {}
    for strategy, instruments in strategy_instruments.items():
        if not instruments:
            results[strategy] = {"status": "NO_INSTRUMENTS", "metrics": None}
            continue
        result = run_shared_capital_backtest(instruments, **kwargs)
        results[strategy] = {"status": "COMPLETED", "metrics": result["metrics"],
                             "trade_count": len(result["trades"])}
    return {
        "method": "fixed_rule_strategy_comparison",
        "parameter_optimisation_performed": False,
        "results": results,
        "warning": "Comparisons are descriptive. Do not select a strategy solely by the highest historical return; consider trade count, costs, drawdown, fold stability and data quality.",
    }
