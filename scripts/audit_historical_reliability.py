from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.historical_reliability import audit_history_directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline historical market-data reliability audit")
    parser.add_argument("--as-of", help="Reference date YYYY-MM-DD for deterministic freshness checks")
    parser.add_argument("--stale-after-days", type=int, default=7)
    parser.add_argument("--suspicious-move-pct", type=float, default=40.0)
    args = parser.parse_args()
    if args.stale_after_days < 0 or args.suspicious_move_pct <= 0:
        parser.error("thresholds must be positive (stale days may be zero)")
    as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
    settings = load_settings()
    history_dir = resolve_project_path("data/historical/market")
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    report = audit_history_directory(
        history_dir, as_of=as_of, stale_after_days=args.stale_after_days,
        suspicious_daily_move_pct=args.suspicious_move_pct,
    )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    csv_path = reports_dir / f"historical_reliability_{stamp}.csv"
    json_path = reports_dir / "historical_reliability_latest.json"
    report.to_csv(csv_path, index=False)
    summary = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "as_of_date": as_of.isoformat(), "history_directory": str(history_dir),
        "ticker_files": len(report),
        "pass": int((report["status"] == "PASS").sum()) if not report.empty else 0,
        "review_required": int((report["status"] == "REVIEW_REQUIRED").sum()) if not report.empty else 0,
        "blocked": int(report["status"].isin(["BLOCKED", "UNUSABLE", "READ_ERROR"]).sum()) if not report.empty else 0,
        "calendar_warning": "Potential calendar gaps are not confirmed missing sessions; an authoritative NSE trading calendar is not included.",
        "provider_warning": "Yahoo adjusted prices and corporate-action fields are provider-supplied and are not exchange-certified.",
        "csv_report": str(csv_path),
        "records": report.where(report.notna(), None).to_dict(orient="records"),
    }
    json_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, indent=2))


if __name__ == "__main__":
    main()
