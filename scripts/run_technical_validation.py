"""Run chronological validation and benchmark diagnostics on the explicitly promoted active universe."""
import json
from datetime import UTC, datetime

import pandas as pd
import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.research_scope import assess_point_in_time_scope, load_csv_if_exists
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.technical.backtest import breakout_entry_signals, run_long_only_backtest
from nse_equity_research.technical.indicators import calculate_indicators
from nse_equity_research.technical.validation import (
    BacktestParameters,
    compare_with_benchmark,
    run_cost_sensitivity,
    run_parameter_sensitivity,
    run_train_test_validation,
    run_walk_forward_validation,
    summarize_walk_forward_stability,
    validate_ohlc,
)


def main() -> None:
    settings = load_settings()
    cfg = yaml.safe_load(resolve_project_path("config/backtest_rules.yaml").read_text(encoding="utf-8"))
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    report_dir = resolve_project_path(settings["data"]["reports_dir"]) / "validation"
    report_dir.mkdir(parents=True, exist_ok=True)
    benchmark = download_with_pause("^NSEI", pause_seconds=float(settings["data"]["request_pause_seconds"]),
                                    period="10y", interval="1d", auto_adjust=False, actions=True)
    benchmark_close = benchmark["Close"] if not benchmark.empty and "Close" in benchmark else pd.Series(dtype=float)
    parameters = BacktestParameters(
        atr_multiple=float(cfg["atr_multiple"]), target_r_multiple=float(cfg["target_r_multiple"]),
        max_holding_bars=int(cfg["max_holding_bars"]),
        fee_bps_per_side=float(cfg["fee_bps_per_side"]),
        slippage_bps_per_side=float(cfg["slippage_bps_per_side"]),
    )
    summary, failures = [], []
    for item in universe.to_dict(orient="records"):
        ticker = item["yahoo_ticker"]
        try:
            prices = download_with_pause(ticker, pause_seconds=float(settings["data"]["request_pause_seconds"]),
                                         period="10y", interval="1d", auto_adjust=False, actions=True)
            quality = validate_ohlc(prices)
            if not quality.get("valid"):
                failures.append({"ticker": ticker, "error": "OHLC validation failed", "quality": quality})
                continue
            indicators = calculate_indicators(prices)
            signals = breakout_entry_signals(indicators)
            backtest_prices = prices.copy()
            backtest_prices["atr_14"] = indicators["atr_14"]
            full = run_long_only_backtest(
                backtest_prices, signals, initial_capital=float(cfg["initial_capital_inr"]),
                risk_fraction=float(cfg["risk_fraction"]), max_capital_fraction=float(cfg["max_capital_fraction"]),
                **parameters.as_kwargs(),
            )
            aligned_benchmark = benchmark_close.reindex(prices.index).dropna()
            comparison = compare_with_benchmark(full, aligned_benchmark, float(cfg["initial_capital_inr"]))
            holdout = run_train_test_validation(
                backtest_prices, signals, train_fraction=0.70,
                initial_capital=float(cfg["initial_capital_inr"]), parameters=parameters,
            )
            walk_forward = run_walk_forward_validation(
                backtest_prices, signals, min_train_fraction=0.50, test_fraction=0.10,
                max_folds=5, initial_capital=float(cfg["initial_capital_inr"]),
                parameters=parameters,
            )
            walk_forward["stability_summary"] = summarize_walk_forward_stability(walk_forward)
            cost_sensitivity = run_cost_sensitivity(
                backtest_prices, signals,
                cost_scenarios=((5.0, 5.0), (10.0, 10.0), (20.0, 20.0)),
                initial_capital=float(cfg["initial_capital_inr"]), parameters=parameters,
            )
            sensitivity = run_parameter_sensitivity(
                backtest_prices, signals, atr_multiples=(1.5, 2.0, 2.5),
                target_r_multiples=(1.5, 2.0, 3.0),
                initial_capital=float(cfg["initial_capital_inr"]),
                fee_bps_per_side=float(cfg["fee_bps_per_side"]),
                slippage_bps_per_side=float(cfg["slippage_bps_per_side"]),
            )
            out = report_dir / ticker.replace("^", "")
            out.mkdir(parents=True, exist_ok=True)
            (out / "benchmark_comparison.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
            (out / "chronological_holdout.json").write_text(json.dumps(holdout, indent=2), encoding="utf-8")
            (out / "walk_forward.json").write_text(json.dumps(walk_forward, indent=2), encoding="utf-8")
            sensitivity.to_csv(out / "parameter_sensitivity.csv", index=False)
            cost_sensitivity.to_csv(out / "cost_sensitivity.csv", index=False)
            (out / "data_quality.json").write_text(json.dumps(quality, indent=2), encoding="utf-8")
            aligned = comparison["aligned_comparison"]
            summary.append({"ticker": ticker, "full_period_return_pct": full["metrics"]["total_return_pct"],
                            "benchmark_return_pct_aligned": aligned["benchmark_total_return_pct_aligned"],
                            "strategy_return_pct_aligned": aligned["strategy_total_return_pct_aligned"],
                            "excess_return_pct_points_aligned": aligned["excess_return_pct_points_aligned"],
                            "benchmark_alignment_status": aligned["status"],
                            "benchmark_common_observations": aligned["common_observations"],
                            "benchmark_start_date": aligned["start_date"],
                            "benchmark_end_date": aligned["end_date"],
                            "train_return_pct": holdout["train"]["total_return_pct"],
                            "test_return_pct": holdout["test"]["total_return_pct"],
                            "test_trade_count": holdout["test"]["trade_count"]})
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            failures.append({"ticker": ticker, "error": str(exc)[:500]})
    if summary:
        pd.DataFrame(summary).to_csv(report_dir / "universe_validation_summary.csv", index=False)
    observed_starts = [str(x["benchmark_start_date"]) for x in summary if x.get("benchmark_start_date")]
    observed_ends = [str(x["benchmark_end_date"]) for x in summary if x.get("benchmark_end_date")]
    if observed_starts and observed_ends:
        period_start, period_end = min(observed_starts), max(observed_ends)
    else:
        period_start = period_end = datetime.now(UTC).date().isoformat()
    research_scope = assess_point_in_time_scope(
        period_start, period_end,
        load_csv_if_exists(resolve_project_path("data/persistence/universe_membership_snapshots.csv")),
        load_csv_if_exists(resolve_project_path("config/security_identity_crosswalk.csv")),
    )
    (report_dir / "research_scope.json").write_text(json.dumps(research_scope, indent=2), encoding="utf-8")
    run_summary = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "universe_count": len(universe), "completed": len(summary), "failed": len(failures),
        "benchmark_ticker": "^NSEI", "benchmark_available": not benchmark_close.empty,
        "research_scope": research_scope,
        "failures": failures,
        "warning": "Research diagnostics only. Benchmark comparisons use exact common sessions and price-only Nifty 50 close data, not a total-return index; benchmark dividends are excluded. The approved active universe is a Yahoo-verified subset and is not a complete or survivorship-controlled NSE universe. Yahoo historical OHLC is used as supplied; strategy dividend treatment depends on the configured price basis and corporate-action fields. Cost stress values are proxies, not a complete Indian transaction-cost schedule. Parameter sensitivity is a predeclared diagnostic grid, not an optimiser; selecting parameters after inspecting test outcomes creates selection bias.",
    }
    (report_dir / "run_summary.json").write_text(json.dumps(run_summary, indent=2), encoding="utf-8")
    print(json.dumps(run_summary, indent=2))


if __name__ == "__main__":
    main()
