import json
import logging
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.market_data import download_with_pause
from nse_equity_research.common.universe import load_universe

logger = logging.getLogger(__name__)



def main() -> None:
    settings = load_settings()
    universe_path = resolve_project_path(settings["universe"]["seed_file"])
    processed_dir = resolve_project_path(settings["data"]["processed_dir"])
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    processed_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    universe = load_universe(universe_path)
    results = []
    successful_frames = []

    for row in universe.to_dict(orient="records"):
        ticker = row["yahoo_ticker"]
        try:
            frame = download_with_pause(
                ticker,
                pause_seconds=float(settings["data"]["request_pause_seconds"]),
                period=settings["data"]["default_period"],
                interval=settings["data"]["interval"],
                auto_adjust=bool(settings["data"]["auto_adjust"]),
                actions=bool(settings["data"]["actions"]),
            )
            if frame.empty:
                results.append({
                    "ticker": ticker, "status": "empty", "records": 0,
                    "message": "Yahoo Finance returned no rows"
                })
                continue

            frame = frame.reset_index()
            frame["symbol"] = row["symbol"]
            frame["company_name"] = row["company_name"]
            successful_frames.append(frame)
            results.append({
                "ticker": ticker, "status": "success", "records": len(frame),
                "message": ""
            })
        except Exception as exc:
            logger.exception("Download failed for %s", ticker)
            results.append({
                "ticker": ticker, "status": "failed", "records": 0,
                "message": str(exc)[:500]
            })

    if successful_frames:
        combined = pd.concat(successful_frames, ignore_index=True)
        combined.to_parquet(processed_dir / "yfinance_smoke_test.parquet", index=False)

    success_count = sum(item["status"] == "success" for item in results)
    report = {
        "provider": "yfinance",
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "universe_file": str(universe_path),
        "tickers_tested": len(results),
        "successful_tickers": success_count,
        "failed_or_empty_tickers": len(results) - success_count,
        "results": results,
        "note": "This is a smoke-test seed, not a complete NSE universe."
    }
    report_path = reports_dir / "yfinance_smoke_test.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

    if success_count == 0:
        raise SystemExit("No ticker returned usable data. Check connectivity and Yahoo availability.")


if __name__ == "__main__":
    main()
