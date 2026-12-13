"""Audit archived fundamental snapshots for temporal integrity, offline."""
from __future__ import annotations

import argparse
import json

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.temporal import audit_statement_temporal_integrity


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", help="Deterministic audit date (YYYY-MM-DD). Defaults to current UTC date.")
    parser.add_argument("--annual-stale-days", type=int, default=550)
    parser.add_argument("--quarterly-stale-days", type=int, default=220)
    args = parser.parse_args()
    settings = load_settings()
    source = resolve_project_path("data/raw/fundamentals")
    output = resolve_project_path(settings["data"]["reports_dir"])
    output.mkdir(parents=True, exist_ok=True)
    snapshots, errors = [], []
    for path in sorted(source.glob("*_fundamentals.json")) if source.exists() else []:
        try: snapshots.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception as exc: errors.append({"file": path.name, "error": str(exc)[:500]})  # noqa: BLE001 - isolate and report unexpected provider/data failures.
    report = audit_statement_temporal_integrity(snapshots, as_of=args.as_of,
        annual_stale_days=args.annual_stale_days, quarterly_stale_days=args.quarterly_stale_days)
    report["source_files_with_parse_errors"] = errors
    report["parse_error_count"] = len(errors)
    report["source_directory"] = "data/raw/fundamentals"
    (output / "fundamental_temporal_integrity_latest.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k != "ticker_audit"}, indent=2, default=str))

if __name__ == "__main__": main()
