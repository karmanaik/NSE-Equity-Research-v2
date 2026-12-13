"""Run a technical backtest using the explicitly promoted active universe."""
import json
from datetime import UTC, datetime

import pandas as pd
import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.corporate_actions import extract_corporate_actions
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.research_scope import assess_point_in_time_scope, load_csv_if_exists
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.technical.backtest import breakout_entry_signals, run_long_only_backtest
from nse_equity_research.technical.backtest_readiness import assess_backtest_readiness
from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel
from nse_equity_research.technical.indicators import calculate_indicators
from nse_equity_research.technical.portfolio import aggregate_independent_sleeves


def main() -> None:
    settings = load_settings()
    backtest_config = yaml.safe_load(resolve_project_path("config/backtest_rules.yaml").read_text(encoding="utf-8"))
    cost_config = yaml.safe_load(resolve_project_path("config/india_cash_costs.yaml").read_text(encoding="utf-8"))
    cost_keys = {"stt_rate", "exchange_rate", "sebi_rate", "stamp_duty_rate", "gst_rate",
                 "brokerage_per_order_inr", "dp_charge_per_sell_order_inr"}
    india_cost_model = IndiaDeliveryCostModel(**{key: cost_config[key] for key in cost_keys})
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    reports = resolve_project_path(settings["data"]["reports_dir"]) / "backtests"
    reports.mkdir(parents=True, exist_ok=True)
    summary, failures, portfolio_inputs, readiness_records = [], [], {}, []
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
            readiness = assess_backtest_readiness(prices)
            readiness_records.append({"ticker": ticker, **readiness})
            if readiness["status"] == "BLOCKED":
                failures.append({"ticker": ticker, "error": "backtest data-integrity gate blocked",
                                 "readiness": readiness})
                continue
            actions = extract_corporate_actions(prices, ticker)
            indicators = calculate_indicators(prices)
            signals = breakout_entry_signals(indicators)
            backtest_prices = prices.copy()
            backtest_prices["atr_14"] = indicators["atr_14"]
            result = run_long_only_backtest(
                backtest_prices, signals,
                initial_capital=float(backtest_config["initial_capital_inr"]),
                risk_fraction=float(backtest_config["risk_fraction"]),
                max_capital_fraction=float(backtest_config["max_capital_fraction"]),
                atr_multiple=float(backtest_config["atr_multiple"]),
                target_r_multiple=float(backtest_config["target_r_multiple"]),
                max_holding_bars=int(backtest_config["max_holding_bars"]),
                slippage_bps_per_side=float(cost_config["slippage_bps_per_side"]),
                india_cost_model=india_cost_model,
                corporate_actions=actions,
                price_basis=str(cost_config["price_basis"]),
                max_participation_rate=float(cost_config["max_participation_rate"]),
            )
            ticker_dir = reports / ticker.replace("^", "")
            ticker_dir.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(result["trades"]).to_csv(ticker_dir / "trades.csv", index=False)
            pd.DataFrame(result["equity_curve"]).to_csv(ticker_dir / "equity_curve.csv", index=False)
            (ticker_dir / "metrics.json").write_text(json.dumps(result["metrics"], indent=2), encoding="utf-8")
            summary.append({"ticker": ticker, **result["metrics"]})
            portfolio_inputs[ticker] = result
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            failures.append({"ticker": ticker, "error": str(exc)[:500]})
    (reports / "data_readiness.json").write_text(
        json.dumps({"records": readiness_records,
                    "warning": "REVIEW_REQUIRED does not block the prototype backtest; inspect flags before interpreting results."},
                   indent=2, default=str), encoding="utf-8")
    valid_ranges = [x for x in readiness_records if x.get("first_date") and x.get("last_date")]
    if valid_ranges:
        period_start = min(x["first_date"] for x in valid_ranges)
        period_end = max(x["last_date"] for x in valid_ranges)
    else:
        period_start = period_end = datetime.now(UTC).date().isoformat()
    snapshot_path = resolve_project_path("data/persistence/universe_membership_snapshots.csv")
    crosswalk_path = resolve_project_path("config/security_identity_crosswalk.csv")
    research_scope = assess_point_in_time_scope(
        period_start, period_end, load_csv_if_exists(snapshot_path),
        load_csv_if_exists(crosswalk_path),
    )
    (reports / "research_scope.json").write_text(
        json.dumps(research_scope, indent=2, default=str), encoding="utf-8")
    if summary:
        pd.DataFrame(summary).to_csv(reports / "universe_summary.csv", index=False)
    if portfolio_inputs:
        portfolio_result = aggregate_independent_sleeves(portfolio_inputs)
        (reports / "portfolio_metrics.json").write_text(
            json.dumps({"metrics": portfolio_result["metrics"],
                        "methodology": portfolio_result["methodology"]}, indent=2), encoding="utf-8")
        pd.DataFrame(portfolio_result["equity_curve"]).to_csv(reports / "portfolio_equity_curve.csv", index=False)
    run_info = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "universe_count": len(universe), "completed": len(summary), "failed": len(failures),
        "failures": failures,
        "portfolio_sleeves": len(portfolio_inputs),
        "data_readiness": {"ready": sum(x["status"] == "READY" for x in readiness_records),
                           "review_required": sum(x["status"] == "REVIEW_REQUIRED" for x in readiness_records),
                           "blocked": sum(x["status"] == "BLOCKED" for x in readiness_records)},
        "backtest_config": backtest_config,
        "india_cost_config": cost_config,
        "research_scope": research_scope,
        "warning": "Prototype backtest; the approved active universe is not all NSE securities. Yahoo OHLC split-adjustment basis and corporate-action completeness must be verified. The data-readiness gate blocks structural failures but does not eliminate survivorship, point-in-time-universe, or parameter-selection bias. Brokerage is illustrative; exchange charges are a baseline and not a broker contract-note reproduction.",
    }
    (reports / "run_summary.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")
    print(json.dumps(run_info, indent=2))


if __name__ == "__main__":
    main()
