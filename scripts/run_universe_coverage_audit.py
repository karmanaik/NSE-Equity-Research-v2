from __future__ import annotations

import json
from datetime import UTC, datetime

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_candidate_universe
from nse_equity_research.common.universe_discovery import audit_historical_coverage


def main() -> None:
    settings = load_settings()
    candidate_path = resolve_project_path(
        settings["universe"].get("candidate_file", "config/yahoo_ticker_candidates.csv")
    )
    historical_dir = resolve_project_path("data/historical/market")
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    processed_dir = resolve_project_path(settings["data"]["processed_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    candidates = load_candidate_universe(candidate_path)
    report, summary = audit_historical_coverage(candidates, historical_dir)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    csv_path = processed_dir / f"universe_history_coverage_{stamp}.csv"
    json_path = reports_dir / f"universe_history_coverage_{stamp}.json"
    report.to_csv(csv_path, index=False)
    summary.update({
        "candidate_file": str(candidate_path),
        "historical_data_directory": str(historical_dir),
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "audit_csv": str(csv_path),
    })
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
