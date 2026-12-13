"""Run an offline consistency audit across technical, fundamental and dashboard outputs."""
from __future__ import annotations

import argparse
import json

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.pipeline_integrity import audit_research_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/reports/research_pipeline_integrity_latest.json")
    args = parser.parse_args()
    settings = load_settings()
    reports = resolve_project_path(settings["data"]["reports_dir"])
    dashboard = resolve_project_path("dashboard/data/dashboard.json")
    result = audit_research_pipeline(reports, dashboard)
    output = resolve_project_path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps({"overall_status": result["overall_status"], "output": str(output),
                      "checks": result["checks"]}, indent=2))
    return 0 if result["overall_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
