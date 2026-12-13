"""Analyse saved Yahoo Finance fundamental snapshots without making network calls."""
from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.engine import analyse_fundamental_snapshot


def main() -> None:
    settings = load_settings()
    source = resolve_project_path("data/raw/fundamentals")
    output = resolve_project_path(settings["data"]["reports_dir"])
    output.mkdir(parents=True, exist_ok=True)
    paths = sorted(source.glob("*_fundamentals.json")) if source.exists() else []
    analyses = []
    for path in paths:
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            analyses.append(analyse_fundamental_snapshot(snapshot))
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            analyses.append({"ticker": path.stem, "analysis_error": str(exc)[:500]})

    rows = []
    for result in analyses:
        valuation = result.get("valuation", {})
        dcf = valuation.get("dcf_scenarios", {})
        mos = valuation.get("margin_of_safety_vs_current_price", {})
        rows.append({
            "ticker": result.get("ticker"),
            "current_price": valuation.get("current_price"),
            "trailing_pe": valuation.get("trailing_pe"),
            "price_to_book": valuation.get("price_to_book"),
            "ev_to_ebitda": valuation.get("ev_to_ebitda"),
            "price_to_free_cash_flow": valuation.get("price_to_free_cash_flow"),
            "dcf_conservative_per_share": dcf.get("conservative", {}).get("value_per_share"),
            "dcf_base_per_share": dcf.get("base", {}).get("value_per_share"),
            "dcf_optimistic_per_share": dcf.get("optimistic", {}).get("value_per_share"),
            "base_margin_of_safety": mos.get("base"),
            "quality_score": result.get("scoring", {}).get("overall_score"),
            "quality_valuation_classification": result.get("quality_vs_valuation", {}).get("classification"),
            "dcf_unavailable_reason": valuation.get("dcf_unavailable_reason"),
            "analysis_error": result.get("analysis_error"),
        })

    pd.DataFrame(rows).to_csv(output / "fundamental_valuation_screen.csv", index=False)
    report = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "provider": "yfinance_saved_snapshots",
        "snapshots_found": len(paths),
        "analyses_completed": sum("analysis_error" not in item for item in analyses),
        "analyses_failed": sum("analysis_error" in item for item in analyses),
        "results": analyses,
        "limitations": [
            "DCF assumptions are illustrative and highly sensitive; not price targets or recommendations.",
            "No unit conversion is performed; source cash-flow, debt, market value and share-count units must be compatible.",
            "Historical valuation percentiles are withheld because point-in-time price and earnings histories are unavailable.",
            "Sector-relative valuation is withheld because comparable peer datasets are not available.",
            "Yahoo Finance financial statement availability dates and consolidated/standalone basis are not reliably supplied.",
        ],
    }
    (output / "fundamental_valuation_screen.json").write_text(
        json.dumps(report, indent=2, allow_nan=False, default=str), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
