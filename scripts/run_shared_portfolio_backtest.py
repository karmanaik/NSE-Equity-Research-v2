"""Run the shared-cash multi-stock portfolio simulation using Yahoo Finance only."""
from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd
import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.corporate_actions import extract_corporate_actions
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.technical.backtest import breakout_entry_signals
from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel
from nse_equity_research.technical.indicators import calculate_indicators
from nse_equity_research.technical.portfolio_simulation import run_shared_capital_backtest


def main() -> None:
    settings = load_settings()
    rules = yaml.safe_load(resolve_project_path("config/portfolio_rules.yaml").read_text(encoding="utf-8"))
    cost = yaml.safe_load(resolve_project_path("config/india_cash_costs.yaml").read_text(encoding="utf-8"))
    keys = {"stt_rate", "exchange_rate", "sebi_rate", "stamp_duty_rate", "gst_rate",
            "brokerage_per_order_inr", "dp_charge_per_sell_order_inr"}
    cost_model = IndiaDeliveryCostModel(**{key: cost[key] for key in keys})
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    instruments, failures = {}, []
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
            frame = prices.copy()
            frame["atr_14"] = indicators["atr_14"]
            signals = breakout_entry_signals(indicators)
            instruments[ticker] = {
                "prices": frame,
                "signals": signals,
                "sector": rules.get("ticker_sectors", {}).get(ticker, "unknown"),
                "corporate_actions": extract_corporate_actions(prices, ticker),
            }
        except Exception as exc:  # retain per-ticker errors without aborting the full run  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            failures.append({"ticker": ticker, "error": str(exc)[:500]})

    benchmark = None
    benchmark_error = None
    benchmark_ticker = str(rules.get("benchmark_ticker", "^NSEI"))
    try:
        benchmark_frame = download_with_pause(
            benchmark_ticker, pause_seconds=float(settings["data"]["request_pause_seconds"]),
            period="10y", interval="1d", auto_adjust=False, actions=False,
        )
        if not benchmark_frame.empty and "Close" in benchmark_frame:
            benchmark = benchmark_frame["Close"].dropna()
        else:
            benchmark_error = "empty benchmark history"
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        benchmark_error = str(exc)[:500]

    if not instruments:
        raise RuntimeError("No ticker histories were successfully downloaded; see failures in console.")
    result = run_shared_capital_backtest(
        instruments,
        initial_capital=float(rules["initial_capital_inr"]),
        risk_fraction=float(rules["risk_fraction_per_trade"]),
        max_positions=int(rules["max_positions"]),
        max_stock_exposure_fraction=float(rules["max_single_stock_exposure_fraction"]),
        max_sector_exposure_fraction=float(rules["max_sector_exposure_fraction"]),
        max_portfolio_open_risk_fraction=float(rules["max_portfolio_open_risk_fraction"]),
        max_drawdown_halt_pct=(float(rules["max_drawdown_halt_pct"])
                               if rules.get("max_drawdown_halt_pct") is not None else None),
        atr_multiple=float(rules["atr_multiple"]),
        target_r_multiple=float(rules["target_r_multiple"]),
        max_holding_bars=int(rules["max_holding_bars"]),
        slippage_bps_per_side=float(rules["slippage_bps_per_side"]),
        max_participation_rate=(float(rules["max_participation_rate"])
                                if rules.get("max_participation_rate") is not None else None),
        india_cost_model=cost_model,
        benchmark=benchmark,
    )
    out = resolve_project_path(settings["data"]["reports_dir"]) / "shared_portfolio"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(result["trades"]).to_csv(out / "trades.csv", index=False)
    pd.DataFrame(result["equity_curve"]).to_csv(out / "equity_curve.csv", index=False)
    pd.DataFrame(result["open_positions"]).to_csv(out / "open_positions.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(result["metrics"], indent=2), encoding="utf-8")
    (out / "correlation_matrix.json").write_text(json.dumps(result["correlation_matrix"], indent=2), encoding="utf-8")
    run_summary = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "engine": "shared_capital_multi_equity_v1",
        "provider": "Yahoo Finance via yfinance",
        "benchmark_ticker": benchmark_ticker,
        "benchmark_error": benchmark_error,
        "universe_count": len(universe), "downloaded_ticker_count": len(instruments),
        "failed_ticker_count": len(failures), "failures": failures,
        "rules": rules, "cost_model": cost_model.metadata(),
        "metrics": result["metrics"], "methodology": result["methodology"],
        "warning": "The explicitly approved active universe is not exhaustive NSE coverage. Results are research simulations, not validated trading performance. Yahoo action history and OHLC adjustment basis require independent review.",
    }
    (out / "run_summary.json").write_text(json.dumps(run_summary, indent=2), encoding="utf-8")
    print(json.dumps(run_summary, indent=2))


if __name__ == "__main__":
    main()
