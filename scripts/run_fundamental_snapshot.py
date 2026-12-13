import json
from datetime import UTC, datetime

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.fundamental.ingestion import (
    fetch_fundamental_snapshot,
    save_fundamental_snapshot,
)


def main() -> None:
    settings = load_settings()
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    output = resolve_project_path("data/raw/fundamentals")
    output.mkdir(parents=True, exist_ok=True)
    results = []

    for item in universe.to_dict(orient="records"):
        ticker = item["yahoo_ticker"]
        snapshot = fetch_fundamental_snapshot(ticker)
        path = save_fundamental_snapshot(snapshot, output)
        statement_count = sum(len(rows) for rows in snapshot["statements"].values())
        results.append({
            "ticker": ticker,
            "file": str(path),
            "statement_rows": statement_count,
            "error_categories": list(snapshot["errors"].keys()),
        })

    report = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "tickers_processed": len(results),
        "results": results,
        "note": "Raw yfinance snapshot only; no fundamental scoring or point-in-time backtest yet.",
    }
    reports = resolve_project_path(settings["data"]["reports_dir"])
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "fundamental_ingestion_run.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
