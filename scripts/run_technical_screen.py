import json
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.technical.engine import analyse_security


def main() -> None:
    settings = load_settings()
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    processed = resolve_project_path(settings["data"]["processed_dir"])
    reports = resolve_project_path(settings["data"]["reports_dir"])
    processed.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    benchmark_return = None
    benchmark_error = None
    try:
        benchmark = download_with_pause(
            "^NSEI", pause_seconds=0,
            period=settings["data"]["default_period"], interval="1d",
            auto_adjust=False, actions=False,
        )
        if len(benchmark) > 63:
            benchmark_return = float(benchmark["Close"].iloc[-1] / benchmark["Close"].iloc[-64] - 1) * 100
        else:
            benchmark_error = "Insufficient Nifty 50 history; relative-strength score will be unavailable."
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        benchmark_error = str(exc)[:500]

    scores = []
    errors = []
    indicator_frames = []

    for item in universe.to_dict(orient="records"):
        symbol = item["yahoo_ticker"]
        try:
            prices = download_with_pause(
                symbol,
                pause_seconds=float(settings["data"]["request_pause_seconds"]),
                period="2y",
                interval="1d",
                auto_adjust=False,
                actions=True,
            )
            if prices.empty:
                errors.append({"ticker": symbol, "error": "empty price history"})
                continue
            indicators, result = analyse_security(symbol, prices, benchmark_return)
            result["symbol"] = item["symbol"]
            scores.append(result)
            latest = indicators.tail(1).copy()
            latest["ticker"] = symbol
            indicator_frames.append(latest.reset_index())
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            errors.append({"ticker": symbol, "error": str(exc)[:500]})

    if scores:
        pd.DataFrame(scores).sort_values("score", ascending=False).to_csv(
            reports / "technical_screen_latest.csv", index=False
        )
    if indicator_frames:
        pd.concat(indicator_frames, ignore_index=True).to_parquet(
            processed / "technical_latest_indicators.parquet", index=False
        )

    report = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "universe_count": len(universe),
        "successful": len(scores),
        "failed": len(errors),
        "benchmark": "^NSEI",
        "benchmark_return_63d_pct": benchmark_return,
        "benchmark_error": benchmark_error,
        "errors": errors,
        "note": "Prototype output. The approved active universe is a Yahoo-verified subset, not all NSE securities.",
    }
    (reports / "technical_screen_run.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
