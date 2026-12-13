"""Analyze saved raw fundamental snapshots and emit quality/consistency reports."""
from __future__ import annotations

import json

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot


def main() -> None:
    settings = load_settings()
    source_dir = resolve_project_path("data/raw/fundamentals")
    output_dir = resolve_project_path(settings["data"]["reports_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshots = sorted(source_dir.glob("*_fundamentals.json")) if source_dir.exists() else []
    analyses = []
    for path in snapshots:
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            analysis = analyse_fundamental_snapshot(snapshot)
            analysis["source_file"] = path.name
            analyses.append(analysis)
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            analyses.append({"ticker": path.name, "analysis_error": str(exc)[:500], "source_file": path.name})

    summary_rows = []
    for item in analyses:
        quality = item.get("data_quality", {})
        sector = item.get("sector_analysis", {})
        scoring = item.get("scoring", {})
        summary_rows.append({
            "ticker": item.get("ticker"),
            "fact_rows": item.get("fact_rows", 0),
            "quality_grade": quality.get("grade"),
            "quality_score": quality.get("score"),
            "quality_issues": ";".join(quality.get("issues", [])),
            "consistency_status": item.get("statement_consistency", {}).get("status"),
            "sector_model": sector.get("sector_model"),
            "sector_coverage_pct": sector.get("coverage_pct"),
            "fundamental_score": scoring.get("overall_score"),
            "analysis_error": item.get("analysis_error"),
        })

    pd.DataFrame(summary_rows).to_csv(output_dir / "fundamental_quality_audit.csv", index=False)
    report = {
        "snapshots_found": len(snapshots),
        "snapshots_analyzed": sum("analysis_error" not in x for x in analyses),
        "analysis_errors": sum("analysis_error" in x for x in analyses),
        "results": analyses,
        "warning": "Provider statement basis and publication availability are not reliably available; no point-in-time fundamental backtest is supported.",
    }
    (output_dir / "fundamental_quality_audit.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
