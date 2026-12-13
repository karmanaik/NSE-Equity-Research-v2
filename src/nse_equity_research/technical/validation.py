"""Chronological validation utilities for the technical research engine.

These helpers deliberately avoid random shuffling. They are diagnostic tools,
not a guarantee that a strategy will generalise to future markets.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from nse_equity_research.technical.backtest import run_long_only_backtest


@dataclass(frozen=True)
class BacktestParameters:
    atr_multiple: float = 2.0
    target_r_multiple: float = 2.0
    max_holding_bars: int = 20
    fee_bps_per_side: float = 5.0
    slippage_bps_per_side: float = 5.0

    def as_kwargs(self) -> dict:
        return asdict(self)


def validate_ohlc(frame: pd.DataFrame) -> dict:
    """Return structural data-quality checks for a daily OHLCV-like frame."""
    required = {"Open", "High", "Low", "Close"}
    missing_columns = sorted(required - set(frame.columns))
    if missing_columns:
        return {"valid": False, "missing_columns": missing_columns}
    if frame.empty:
        return {"valid": False, "error": "empty_frame"}

    idx = pd.DatetimeIndex(frame.index)
    numeric = frame[list(required)].apply(pd.to_numeric, errors="coerce")
    finite = np.isfinite(numeric.to_numpy(dtype=float)).all(axis=1)
    high_low = numeric["High"] >= numeric["Low"]
    high_open_close = numeric["High"] >= numeric[["Open", "Close"]].max(axis=1)
    low_open_close = numeric["Low"] <= numeric[["Open", "Close"]].min(axis=1)
    positive = (numeric > 0).all(axis=1)
    checks = {
        "duplicate_timestamps": int(idx.duplicated().sum()),
        "non_monotonic_timestamps": int(not idx.is_monotonic_increasing),
        "invalid_numeric_rows": int((~finite).sum()),
        "non_positive_price_rows": int((~positive).sum()),
        "high_below_low_rows": int((~high_low).sum()),
        "high_below_open_or_close_rows": int((~high_open_close).sum()),
        "low_above_open_or_close_rows": int((~low_open_close).sum()),
    }
    checks["valid"] = all(value == 0 for key, value in checks.items() if key != "valid")
    return checks


def buy_and_hold_metrics(close: pd.Series, initial_capital: float = 100_000.0) -> dict:
    """Calculate a simple close-to-close buy-and-hold benchmark."""
    prices = pd.to_numeric(close, errors="coerce").dropna().sort_index()
    prices = prices[prices > 0]
    if len(prices) < 2:
        return {"observations": len(prices), "total_return_pct": None, "max_drawdown_pct": None,
                "sharpe_daily_annualised": None, "ending_value_inr": None}
    equity = initial_capital * prices / prices.iloc[0]
    returns = equity.pct_change().dropna()
    std = returns.std(ddof=1) if len(returns) > 1 else np.nan
    sharpe = returns.mean() / std * np.sqrt(252) if np.isfinite(std) and std > 0 else None
    drawdown = equity / equity.cummax() - 1
    return {
        "observations": len(prices),
        "total_return_pct": round(float((equity.iloc[-1] / initial_capital - 1) * 100), 4),
        "max_drawdown_pct": round(float(drawdown.min() * 100), 4),
        "sharpe_daily_annualised": round(float(sharpe), 4) if sharpe is not None else None,
        "ending_value_inr": round(float(equity.iloc[-1]), 2),
    }


def _normalise_daily_index(index: pd.Index) -> pd.DatetimeIndex:
    """Normalise timestamps to timezone-naive calendar dates for session matching."""
    parsed = pd.to_datetime(index, errors="coerce", utc=True)
    if isinstance(parsed, pd.Series):
        parsed = pd.DatetimeIndex(parsed)
    return pd.DatetimeIndex(parsed).tz_convert(None).normalize()


def align_benchmark_to_strategy(strategy_result: dict, benchmark_close: pd.Series) -> dict:
    """Align a price-only benchmark to the strategy's actual equity-curve dates.

    Exact common session dates are used; no forward-fill or interpolation is
    performed. The strategy and benchmark are both rebased at the first common
    date so their comparison spans identical observations.
    """
    curve = strategy_result.get("equity_curve", [])
    if not curve:
        return {"status": "UNAVAILABLE", "reason": "strategy_equity_curve_missing",
                "common_observations": 0, "strategy_equity": None, "benchmark_close": None}
    strategy_frame = pd.DataFrame(curve)
    if not {"date", "equity"}.issubset(strategy_frame.columns):
        return {"status": "UNAVAILABLE", "reason": "strategy_equity_curve_schema_invalid",
                "common_observations": 0, "strategy_equity": None, "benchmark_close": None}
    strategy_frame["session"] = _normalise_daily_index(pd.Index(strategy_frame["date"]))
    strategy_frame["equity"] = pd.to_numeric(strategy_frame["equity"], errors="coerce")
    strategy_frame = strategy_frame.dropna(subset=["session", "equity"])
    strategy_frame = strategy_frame[np.isfinite(strategy_frame["equity"].to_numpy(dtype=float))]
    strategy_frame = strategy_frame.drop_duplicates("session", keep="last")

    benchmark = pd.to_numeric(benchmark_close, errors="coerce")
    benchmark_frame = pd.DataFrame({"close": benchmark.to_numpy()},
                                   index=_normalise_daily_index(benchmark.index))
    benchmark_frame = benchmark_frame[np.isfinite(benchmark_frame["close"].to_numpy(dtype=float))]
    benchmark_frame = benchmark_frame[benchmark_frame["close"] > 0]
    benchmark_frame = benchmark_frame[~benchmark_frame.index.duplicated(keep="last")]
    strategy_frame = strategy_frame.set_index("session")
    common = strategy_frame.join(benchmark_frame, how="inner").sort_index()
    if len(common) < 2:
        return {"status": "UNAVAILABLE", "reason": "fewer_than_two_common_sessions",
                "common_observations": len(common), "strategy_equity": None,
                "benchmark_close": None}
    if (common["equity"] <= 0).any():
        return {"status": "UNAVAILABLE", "reason": "non_positive_strategy_equity",
                "common_observations": len(common), "strategy_equity": None,
                "benchmark_close": None}
    strategy_values = common["equity"] / common["equity"].iloc[0]
    benchmark_values = common["close"] / common["close"].iloc[0]
    strategy_return = float((strategy_values.iloc[-1] - 1.0) * 100.0)
    benchmark_return = float((benchmark_values.iloc[-1] - 1.0) * 100.0)
    return {
        "status": "ALIGNED",
        "common_observations": len(common),
        "start_date": str(common.index[0].date()),
        "end_date": str(common.index[-1].date()),
        "strategy_total_return_pct_aligned": round(strategy_return, 4),
        "benchmark_total_return_pct_aligned": round(benchmark_return, 4),
        "excess_return_pct_points_aligned": round(strategy_return - benchmark_return, 4),
        "strategy_equity": strategy_values,
        "benchmark_close": benchmark_values,
    }


def compare_with_benchmark(strategy_result: dict, benchmark_close: pd.Series,
                           initial_capital: float = 100_000.0) -> dict:
    """Compare strategy and price-only benchmark on identical common sessions."""
    alignment = align_benchmark_to_strategy(strategy_result, benchmark_close)
    strategy = strategy_result.get("metrics", {})
    benchmark = buy_and_hold_metrics(benchmark_close, initial_capital)
    aligned_metrics = {key: alignment.get(key) for key in (
        "status", "common_observations", "start_date", "end_date",
        "strategy_total_return_pct_aligned", "benchmark_total_return_pct_aligned",
        "excess_return_pct_points_aligned", "reason")}
    return {
        "strategy": strategy,
        "benchmark_buy_and_hold_full_series": benchmark,
        "benchmark_buy_and_hold": benchmark,
        "excess_return_pct_points": aligned_metrics["excess_return_pct_points_aligned"],
        "aligned_comparison": aligned_metrics,
        "benchmark_basis": "price_only_close_to_close",
        "comparison_note": (
            "Aligned comparison uses exact common session dates, rebases both series at the first common date, "
            "and does not forward-fill missing benchmark sessions. Benchmark is price-only, not a total-return "
            "index; dividends are therefore not included in the benchmark. Strategy costs are reflected only "
            "as configured in its backtest. Aligned return is a common-period diagnostic and may differ from "
            "the strategy's headline return, which is measured from initial capital."
        ),
        "alignment": aligned_metrics,
    }


def chronological_split(index: pd.Index, train_fraction: float = 0.70) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Return inclusive train end and test start timestamps for an ordered index."""
    if not 0.5 <= train_fraction < 1:
        raise ValueError("train_fraction must be in [0.5, 1).")
    dates = pd.DatetimeIndex(index).drop_duplicates().sort_values()
    if len(dates) < 20:
        raise ValueError("At least 20 observations are required for chronological splitting.")
    split_pos = int(len(dates) * train_fraction)
    split_pos = min(max(split_pos, 1), len(dates) - 1)
    return dates[split_pos - 1], dates[split_pos]


def run_train_test_validation(prices: pd.DataFrame, signals: pd.Series, *,
                              train_fraction: float = 0.70,
                              initial_capital: float = 100_000.0,
                              parameters: BacktestParameters | None = None) -> dict:
    """Run independent train and test simulations with no position carry-over.

    The test segment starts at the first test date. Signals dated before that
    date are disabled; therefore the first possible test entry is the session
    after a signal generated on the first test date's close.
    """
    if prices.empty:
        raise ValueError("prices cannot be empty")
    params = parameters or BacktestParameters()
    train_end, test_start = chronological_split(prices.index, train_fraction)
    frame = prices.sort_index()
    signal_series = signals.reindex(frame.index).fillna(False).astype(bool)
    train_mask = frame.index <= train_end
    test_mask = frame.index >= test_start
    train_result = run_long_only_backtest(frame.loc[train_mask], signal_series.loc[train_mask],
                                          initial_capital=initial_capital, **params.as_kwargs())
    test_result = run_long_only_backtest(frame.loc[test_mask], signal_series.loc[test_mask],
                                         initial_capital=initial_capital, **params.as_kwargs())
    return {
        "train_period": {"start": str(frame.loc[train_mask].index[0]), "end": str(train_end)},
        "test_period": {"start": str(test_start), "end": str(frame.loc[test_mask].index[-1])},
        "train": train_result["metrics"],
        "test": test_result["metrics"],
        "parameters": params.as_kwargs(),
        "methodology": "Chronological holdout; separate capital reset for each segment; no random shuffling; test signals are restricted to test dates.",
    }


def expanding_walk_forward(index: pd.Index, *, min_train_fraction: float = 0.50,
                            test_fraction: float = 0.10, max_folds: int = 5) -> list[dict]:
    """Create expanding-window folds with non-overlapping test windows."""
    dates = pd.DatetimeIndex(index).drop_duplicates().sort_values()
    if len(dates) < 30:
        raise ValueError("At least 30 observations are required for walk-forward folds.")
    if not 0.3 <= min_train_fraction < 0.9 or not 0.05 <= test_fraction < 0.5:
        raise ValueError("Invalid walk-forward fractions.")
    first_test = max(1, int(len(dates) * min_train_fraction))
    test_size = max(1, int(len(dates) * test_fraction))
    folds = []
    start = first_test
    while start < len(dates) and len(folds) < max_folds:
        end = min(start + test_size, len(dates))
        folds.append({"train_start": str(dates[0]), "train_end": str(dates[start - 1]),
                      "test_start": str(dates[start]), "test_end": str(dates[end - 1])})
        start = end
    return folds



def run_walk_forward_validation(prices: pd.DataFrame, signals: pd.Series, *,
                               min_train_fraction: float = 0.50,
                               test_fraction: float = 0.10, max_folds: int = 5,
                               initial_capital: float = 100_000.0,
                               parameters: BacktestParameters | None = None) -> dict:
    """Run each expanding-window test fold independently.

    This first implementation uses fixed, predeclared parameters in every
    fold. It measures temporal stability; it does not tune parameters on the
    training segment.
    """
    if prices.empty:
        raise ValueError("prices cannot be empty")
    params = parameters or BacktestParameters()
    frame = prices.sort_index()
    signal_series = signals.reindex(frame.index).fillna(False).astype(bool)
    fold_specs = expanding_walk_forward(frame.index, min_train_fraction=min_train_fraction,
                                        test_fraction=test_fraction, max_folds=max_folds)
    fold_results = []
    for number, fold in enumerate(fold_specs, start=1):
        test_start = pd.Timestamp(fold["test_start"])
        test_end = pd.Timestamp(fold["test_end"])
        test_prices = frame.loc[(frame.index >= test_start) & (frame.index <= test_end)]
        test_signals = signal_series.reindex(test_prices.index)
        result = run_long_only_backtest(test_prices, test_signals,
                                        initial_capital=initial_capital, **params.as_kwargs())
        fold_results.append({"fold": number, **fold, "metrics": result["metrics"]})
    return {"folds": fold_results, "fold_count": len(fold_results),
            "parameters": params.as_kwargs(),
            "methodology": "Expanding training window with sequential, non-overlapping test windows. Fixed parameters; independent capital reset per test fold; no position carry-over."}


def run_parameter_sensitivity(prices: pd.DataFrame, signals: pd.Series, *,
                              atr_multiples: Iterable[float] = (1.5, 2.0, 2.5),
                              target_r_multiples: Iterable[float] = (1.5, 2.0, 3.0),
                              initial_capital: float = 100_000.0,
                              fee_bps_per_side: float = 5.0,
                              slippage_bps_per_side: float = 5.0) -> pd.DataFrame:
    """Evaluate a small predeclared parameter grid; not an optimiser."""
    rows = []
    for atr_multiple in atr_multiples:
        for target_r in target_r_multiples:
            result = run_long_only_backtest(
                prices, signals, initial_capital=initial_capital,
                atr_multiple=float(atr_multiple), target_r_multiple=float(target_r),
                fee_bps_per_side=fee_bps_per_side,
                slippage_bps_per_side=slippage_bps_per_side,
            )
            rows.append({"atr_multiple": float(atr_multiple), "target_r_multiple": float(target_r),
                         **result["metrics"]})
    return pd.DataFrame(rows).sort_values(["atr_multiple", "target_r_multiple"]).reset_index(drop=True)


def run_cost_sensitivity(prices: pd.DataFrame, signals: pd.Series, *,
                         cost_scenarios: Iterable[tuple[float, float]] = ((5.0, 5.0), (10.0, 10.0), (20.0, 20.0)),
                         initial_capital: float = 100_000.0,
                         parameters: BacktestParameters | None = None) -> pd.DataFrame:
    """Stress the same fixed strategy under predeclared per-side fee/slippage pairs.

    Scenarios are diagnostics, not estimates of actual broker/exchange charges.
    The caller must separately model applicable taxes, duties, impact and liquidity.
    """
    params = parameters or BacktestParameters()
    rows = []
    for fee_bps, slippage_bps in cost_scenarios:
        if fee_bps < 0 or slippage_bps < 0:
            raise ValueError("Cost sensitivity values cannot be negative.")
        result = run_long_only_backtest(
            prices, signals, initial_capital=initial_capital,
            atr_multiple=params.atr_multiple, target_r_multiple=params.target_r_multiple,
            max_holding_bars=params.max_holding_bars, fee_bps_per_side=float(fee_bps),
            slippage_bps_per_side=float(slippage_bps),
        )
        rows.append({"fee_bps_per_side": float(fee_bps),
                     "slippage_bps_per_side": float(slippage_bps), **result["metrics"]})
    return pd.DataFrame(rows).sort_values(
        ["fee_bps_per_side", "slippage_bps_per_side"]
    ).reset_index(drop=True)


def summarize_walk_forward_stability(walk_forward_result: dict) -> dict:
    """Summarize out-of-sample fold dispersion without declaring a strategy valid.

    Folds are independent capital-reset simulations. Median and positive-fold
    share are descriptive and must be read alongside fold trade counts.
    """
    folds = walk_forward_result.get("folds", [])
    returns = []
    trade_counts = []
    for fold in folds:
        metrics = fold.get("metrics", {})
        value = metrics.get("total_return_pct")
        if value is not None and np.isfinite(value):
            returns.append(float(value))
        count = metrics.get("trade_count")
        if count is not None:
            trade_counts.append(int(count))
    if not returns:
        return {"status": "INSUFFICIENT_FOLD_RESULTS", "fold_count": len(folds),
                "median_fold_return_pct": None, "positive_fold_pct": None,
                "total_test_trades": int(sum(trade_counts))}
    return {
        "status": "DESCRIPTIVE_ONLY",
        "fold_count": len(folds),
        "folds_with_return": len(returns),
        "median_fold_return_pct": round(float(np.median(returns)), 4),
        "positive_fold_pct": round(float(np.mean(np.asarray(returns) > 0) * 100), 2),
        "worst_fold_return_pct": round(float(min(returns)), 4),
        "best_fold_return_pct": round(float(max(returns)), 4),
        "total_test_trades": int(sum(trade_counts)),
        "median_trades_per_fold": round(float(np.median(trade_counts)), 2) if trade_counts else None,
        "warning": "Small fold counts or sparse trades make these summaries unstable; this is not proof of predictive validity.",
    }
