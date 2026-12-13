from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from nse_equity_research.common.candidate_batch import build_candidate_batch_report
from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.historical_reliability import audit_history_directory
from nse_equity_research.common.universe import load_candidate_universe
from nse_equity_research.common.universe_promotion import load_history_coverage
from nse_equity_research.common.universe_registry import load_registry


def latest_file(directory: Path, pattern: str) -> Path | None:
    files = list(directory.glob(pattern)) if directory.exists() else []
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an offline candidate batch report; no Yahoo requests or promotions.")
    parser.add_argument("--candidate-file", default="config/yahoo_ticker_candidates.csv")
    parser.add_argument("--registry-file", default="data/persistence/universe_verification_registry.csv")
    parser.add_argument("--history-file", default="", help="Optional explicit history coverage CSV")
    parser.add_argument("--active-file", default="config/universe_active.csv")
    args = parser.parse_args()
    settings = load_settings()
    candidates = load_candidate_universe(resolve_project_path(args.candidate_file))
    registry = load_registry(resolve_project_path(args.registry_file))
    processed = resolve_project_path(settings["data"]["processed_dir"])
    history_path = resolve_project_path(args.history_file) if args.history_file else latest_file(processed, "universe_history_coverage_*.csv")
    history = load_history_coverage(history_path)
    active_path = resolve_project_path(args.active_file)
    active = pd.read_csv(active_path, dtype=str).fillna("") if active_path.exists() else pd.DataFrame()
    historical_dir = resolve_project_path("data/historical/market")
    reliability = audit_history_directory(historical_dir)
    report = build_candidate_batch_report(
        candidates, registry, history, active, reliability,
        historical_dir=historical_dir,
    )
    reports = resolve_project_path(settings["data"]["reports_dir"])
    reports.mkdir(parents=True, exist_ok=True)
    csv_path = reports / "candidate_batch_status_latest.csv"
    json_path = reports / "candidate_batch_status_latest.json"
    report.to_csv(csv_path, index=False)
    summary = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "candidate_count": len(report),
        "identity_verified_count": int(report["identity_status"].eq("yahoo_equity_verified").sum()) if not report.empty else 0,
        "history_capture_success_count": int(report["history_capture_status"].eq("success").sum()) if not report.empty else 0,
        "history_quality_pass_count": int(report["history_quality_status"].eq("history_available_quality_checks_passed").sum()) if not report.empty else 0,
        "historical_reliability_review_count": int(report["historical_reliability_status"].eq("REVIEW_REQUIRED").sum()) if not report.empty else 0,
        "historical_reliability_blocked_count": int(report["historical_reliability_status"].isin(["BLOCKED", "UNUSABLE", "READ_ERROR"]).sum()) if not report.empty else 0,
        "active_count": int(report["active_status"].eq("approved_for_research").sum()) if not report.empty else 0,
        "history_coverage_source": str(history_path) if history_path else None,
        "report_csv": str(csv_path),
        "network_requests_made": 0,
        "budget_reservations_made": 0,
        "promotions_made": 0,
        "scope_warning": "Yahoo candidate status is not proof of current NSE listing or complete NSE coverage",
        "next_step": "Run the budgeted candidate_verification workflow or local queue; then audit history and complete manual review.",
    }
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
