import json
import time
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot
from nse_equity_research.fundamental.ingestion import (
    fetch_fundamental_snapshot,
    save_fundamental_snapshot,
)
from nse_equity_research.fundamental.normalization import normalize_statement_rows


def main() -> None:
    settings = load_settings()
    universe = load_active_universe(resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv")))
    raw_dir = resolve_project_path("data/raw/fundamentals")
    processed_dir = resolve_project_path("data/processed/fundamentals")
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    processed_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    analyses = []
    fact_frames = []
    for item in universe.to_dict(orient="records"):
        ticker = item["yahoo_ticker"]
        try:
            snapshot = fetch_fundamental_snapshot(ticker)
            save_fundamental_snapshot(snapshot, raw_dir)
            time.sleep(2.0)  # conservative pacing for the unofficial Yahoo Finance interface
            analysis = analyse_fundamental_snapshot(snapshot)
            frame = normalize_statement_rows(snapshot)
        except Exception as exc:  # noqa: BLE001 - one bad ticker must not stop the run
            print(f"{ticker}: {exc}")
            continue
        analyses.append(analysis)
        if not frame.empty:
            fact_frames.append(frame)

    summary_rows = []
    for result in analyses:
        row = {"ticker": result["ticker"], **result["metrics"]}
        row.update({f"score_{k}": v for k, v in result["scoring"]["component_scores"].items()})
        row.update({"overall_score": result["scoring"]["overall_score"],
                    "classification": result["scoring"]["classification"],
                    "dimensions_available": result["scoring"]["dimensions_available"],
                    "data_quality_grade": result["data_quality"]["grade"],
                    "data_quality_score": result["data_quality"]["score"],
                    "data_quality_issues": ";".join(result["data_quality"]["issues"]),
                    "statement_consistency_status": result["statement_consistency"]["status"]})
        summary_rows.append(row)

    pd.DataFrame(summary_rows).to_csv(processed_dir / "fundamental_screen.csv", index=False)
    if fact_frames:
        pd.concat(fact_frames, ignore_index=True).to_parquet(processed_dir / "normalized_facts.parquet", index=False)

    report = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "tickers_processed": len(analyses),
        "results": analyses,
        "note": "Prototype research output. No security should be classified as investable from this score alone.",
    }
    (reports_dir / "fundamental_analysis.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"tickers_processed": len(analyses), "output": str(processed_dir)}, indent=2))


if __name__ == "__main__":
    main()
