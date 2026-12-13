"""Run fixed-strategy portfolio comparison, walk-forward and regime diagnostics."""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.corporate_actions import extract_corporate_actions
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.common.usage_budget import (
    directory_size_bytes,
    finish_run,
    preflight,
)
from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel
from nse_equity_research.technical.indicators import calculate_indicators
from nse_equity_research.technical.portfolio_simulation import run_shared_capital_backtest
from nse_equity_research.technical.portfolio_validation import (
    STRATEGY_NAMES,
    build_strategy_signal_series,
    compare_fixed_portfolio_strategies,
    run_portfolio_walk_forward,
    summarize_returns_by_regime,
)


def _json_default(value):
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Cannot JSON-serialize {type(value).__name__}")


def _run_validation() -> None:
    settings = load_settings()
    rules = yaml.safe_load(resolve_project_path("config/portfolio_rules.yaml").read_text(encoding="utf-8"))
    validation = yaml.safe_load(resolve_project_path("config/portfolio_validation.yaml").read_text(encoding="utf-8"))
    cost = yaml.safe_load(resolve_project_path("config/india_cash_costs.yaml").read_text(encoding="utf-8"))
    cost_keys = {"stt_rate", "exchange_rate", "sebi_rate", "stamp_duty_rate", "gst_rate",
                 "brokerage_per_order_inr", "dp_charge_per_sell_order_inr"}
    cost_model = IndiaDeliveryCostModel(**{key: cost[key] for key in cost_keys})
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))

    benchmark_ticker = str(rules.get("benchmark_ticker", "^NSEI"))
    benchmark_frame = download_with_pause(
        benchmark_ticker, pause_seconds=float(settings["data"]["request_pause_seconds"]),
        period="10y", interval="1d", auto_adjust=False, actions=False,
    )
    if benchmark_frame.empty or "Close" not in benchmark_frame:
        raise RuntimeError(f"Unable to download benchmark {benchmark_ticker}")
    benchmark_close = benchmark_frame["Close"].dropna()

    strategy_instruments = {name: {} for name in STRATEGY_NAMES}
    failures = []
    signal_counts = {}
    for item in universe.to_dict(orient="records"):
        ticker = item["yahoo_ticker"]
        try:
            prices = download_with_pause(
                ticker, pause_seconds=float(settings["data"]["request_pause_seconds"]),
                period="10y", interval="1d", auto_adjust=False, actions=True,
            )
            if prices.empty:
                failures.append({"ticker": ticker, "error": "empty price history"})
                continue
            indicators = calculate_indicators(prices)
            sim_prices = prices.copy()
            sim_prices["atr_14"] = indicators["atr_14"]
            sector = rules.get("ticker_sectors", {}).get(ticker, "unknown")
            actions = extract_corporate_actions(prices, ticker)
            for strategy in STRATEGY_NAMES:
                signals = build_strategy_signal_series(
                    indicators, strategy=strategy, benchmark_close=benchmark_close
                )
                strategy_instruments[strategy][ticker] = {
                    "prices": sim_prices,
                    "signals": signals,
                    "sector": sector,
                    "corporate_actions": actions,
                }
                signal_counts.setdefault(strategy, {})[ticker] = int(signals.sum())
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            failures.append({"ticker": ticker, "error": str(exc)[:500]})

    strategy_instruments = {name: data for name, data in strategy_instruments.items() if data}
    if not strategy_instruments:
        raise RuntimeError("No ticker histories downloaded successfully")

    backtest_kwargs = {
        "initial_capital": float(rules["initial_capital_inr"]),
        "risk_fraction": float(rules["risk_fraction_per_trade"]),
        "max_positions": int(rules["max_positions"]),
        "max_stock_exposure_fraction": float(rules["max_single_stock_exposure_fraction"]),
        "max_sector_exposure_fraction": float(rules["max_sector_exposure_fraction"]),
        "max_portfolio_open_risk_fraction": float(rules["max_portfolio_open_risk_fraction"]),
        "max_drawdown_halt_pct": (float(rules["max_drawdown_halt_pct"])
                                   if rules.get("max_drawdown_halt_pct") is not None else None),
        "atr_multiple": float(rules["atr_multiple"]),
        "target_r_multiple": float(rules["target_r_multiple"]),
        "max_holding_bars": int(rules["max_holding_bars"]),
        "slippage_bps_per_side": float(rules["slippage_bps_per_side"]),
        "max_participation_rate": (float(rules["max_participation_rate"])
                                    if rules.get("max_participation_rate") is not None else None),
        "india_cost_model": cost_model,
    }

    comparison = compare_fixed_portfolio_strategies(
        strategy_instruments, backtest_kwargs={**backtest_kwargs, "benchmark": benchmark_close}
    )
    walk_forward = {}
    regime_analysis = {}
    for strategy, instruments in strategy_instruments.items():
        walk_forward[strategy] = run_portfolio_walk_forward(
            instruments,
            n_folds=int(validation["walk_forward"]["folds"]),
            min_history_fraction=float(validation["walk_forward"]["min_history_fraction"]),
            benchmark=benchmark_close,
            backtest_kwargs=backtest_kwargs,
        )
        full_result = run_shared_capital_backtest(
            instruments, benchmark=benchmark_close, **backtest_kwargs
        )
        regime_analysis[strategy] = summarize_returns_by_regime(
            pd.DataFrame(full_result["equity_curve"]), benchmark_close,
            sma_window=int(validation["market_regime"]["benchmark_sma_window"]),
            slope_lookback=int(validation["market_regime"]["benchmark_slope_lookback"]),
        )

    stress_rows = []
    for strategy, instruments in strategy_instruments.items():
        for scenario in validation["stress_scenarios"]:
            result = run_shared_capital_backtest(
                instruments,
                benchmark=benchmark_close,
                **{**backtest_kwargs,
                   "slippage_bps_per_side": float(scenario["slippage_bps_per_side"]),
                   "max_participation_rate": float(scenario["max_participation_rate"])},
            )
            stress_rows.append({"strategy": strategy, "scenario": scenario["name"],
                                "slippage_bps_per_side": scenario["slippage_bps_per_side"],
                                "max_participation_rate": scenario["max_participation_rate"],
                                **result["metrics"]})

    out = resolve_project_path(settings["data"]["reports_dir"]) / "portfolio_validation"
    out.mkdir(parents=True, exist_ok=True)
    (out / "strategy_comparison.json").write_text(
        json.dumps(comparison, indent=2, default=_json_default), encoding="utf-8")
    (out / "walk_forward.json").write_text(
        json.dumps(walk_forward, indent=2, default=_json_default), encoding="utf-8")
    (out / "market_regime_analysis.json").write_text(
        json.dumps(regime_analysis, indent=2, default=_json_default), encoding="utf-8")
    pd.DataFrame(stress_rows).to_csv(out / "stress_sensitivity.csv", index=False)
    (out / "signal_counts.json").write_text(json.dumps(signal_counts, indent=2), encoding="utf-8")
    summary = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "provider": "Yahoo Finance via yfinance",
        "benchmark_ticker": benchmark_ticker,
        "universe_count": len(universe),
        "downloaded_ticker_count": len(set().union(*[set(x) for x in strategy_instruments.values()])),
        "failed_ticker_count": len(failures), "failures": failures,
        "strategies_evaluated": list(strategy_instruments),
        "validation_config": validation,
        "portfolio_rules": rules,
        "cost_model": cost_model.metadata(),
        "parameter_optimisation_performed": False,
        "limitations": [
            "The explicitly approved active universe is a Yahoo-verified subset and is not exhaustive NSE coverage.",
            "Yahoo Finance is unofficial and may contain missing, revised or inconsistent data.",
            "The fixed strategy comparison is descriptive and does not establish predictive validity.",
            "Walk-forward folds reset capital independently; they are not one continuous portfolio.",
            "Market regime labels are benchmark-based diagnostics, not a trading filter.",
            "Fundamental strategy validation is separate and remains blocked without point-in-time public-availability data.",
        ],
    }
    (out / "run_summary.json").write_text(
        json.dumps(summary, indent=2, default=_json_default), encoding="utf-8")
    print(json.dumps(summary, indent=2, default=_json_default))


def main() -> None:
    """Run under the same monthly allowance as the scheduled Yahoo pipeline."""
    root = Path(__file__).resolve().parents[1]
    usage_config = yaml.safe_load((root / "config/usage_budget.yaml").read_text(encoding="utf-8"))
    ledger = root / "data/persistence/monthly_usage.json"
    branch_bytes = directory_size_bytes([".git", "data"], root=root)
    reservation = preflight(ledger, usage_config, persistence_size_bytes=branch_bytes)
    run_id = reservation["run_id"]
    started = time.monotonic()
    success = False
    try:
        _run_validation()
        success = True
    finally:
        snapshot = root / "data/snapshots/research-state.zip"
        snapshot_bytes = snapshot.stat().st_size if snapshot.exists() else 0
        finish_run(
            ledger, run_id, (time.monotonic() - started) / 60.0,
            snapshot_bytes=snapshot_bytes, success=success, limits=usage_config,
        )


if __name__ == "__main__":
    main()
