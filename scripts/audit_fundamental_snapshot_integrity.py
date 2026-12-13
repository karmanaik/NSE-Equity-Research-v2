"""Offline structural audit of archived fundamental snapshot JSON files."""
from __future__ import annotations

import json

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.snapshot_integrity import audit_fundamental_snapshot_collection


def main() -> None:
    settings = load_settings()
    source = resolve_project_path("data/raw/fundamentals")
    output = resolve_project_path(settings["data"]["reports_dir"])
    output.mkdir(parents=True, exist_ok=True)
    snapshots, parse_errors = [], []
    files = sorted(source.glob("*_fundamentals.json")) if source.exists() else []
    for path in files:
        try:
            snapshots.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            parse_errors.append({"file": path.name, "error": str(exc)[:500]})
    report = audit_fundamental_snapshot_collection(snapshots)
    report["source_file_count"] = len(files)
    report["parse_errors"] = parse_errors
    report["parse_error_count"] = len(parse_errors)
    if parse_errors and report["status"] == "PASS":
        report["status"] = "REVIEW"
    report["source_directory"] = "data/raw/fundamentals"
    destination = output / "fundamental_snapshot_integrity_latest.json"
    destination.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "results"}, indent=2))
    print(f"Report: {destination}")


if __name__ == "__main__":
    main()
