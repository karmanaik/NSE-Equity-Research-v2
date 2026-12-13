"""Run peer-relative fundamental comparisons from the latest saved snapshots."""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pandas as pd
import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.metrics import calculate_annual_metrics
from nse_equity_research.fundamental.normalization import normalize_statement_rows
from nse_equity_research.fundamental.peer_analysis import (
    apply_fundamental_filters,
    build_company_research_report,
    compare_companies,
)


def _json_safe(value):
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and (pd.isna(value) or value in (float("inf"), float("-inf"))):
        return None
    if pd.isna(value) if not isinstance(value, (str, bytes, bool, int, float, type(None))) else False:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def main() -> None:
    settings = load_settings()
    raw_dir = resolve_project_path("data/raw/fundamentals")
    report_dir = resolve_project_path(settings["data"]["reports_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)
    config_path = resolve_project_path("config/fundamental_screen.yaml")
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    config = config or {}

    latest_by_ticker: dict[str, dict] = {}
    errors: list[dict] = []
    for path in sorted(raw_dir.glob("*_fundamentals.json")) if raw_dir.exists() else []:
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            ticker = str(snapshot.get("ticker") or "").upper()
            if ticker and (ticker not in latest_by_ticker or str(snapshot.get("retrieved_at_utc", "")) > str(latest_by_ticker[ticker].get("retrieved_at_utc", ""))):
                latest_by_ticker[ticker] = snapshot
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            errors.append({"file": path.name, "error": str(exc)[:400]})

    records = []
    for ticker, snapshot in sorted(latest_by_ticker.items()):
        facts = normalize_statement_rows(snapshot)
        basis = facts.get("statement_basis", pd.Series(dtype=object)).dropna().unique().tolist() if not facts.empty else []
        # Do not merge unknown/standalone/consolidated facts. If there is exactly one
        # basis group, use it; otherwise omit metrics pending explicit basis selection.
        if len(basis) > 1:
            metrics = {}
        else:
            metrics = calculate_annual_metrics(facts, snapshot.get("info", {})) if not facts.empty else {}
        info = snapshot.get("info", {})
        records.append({
            "ticker": ticker,
            "company_name": info.get("longName") or info.get("shortName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "currency": info.get("currency"),
            "metrics": metrics,
            "statement_basis": basis[0] if len(basis) == 1 else "unknown_or_mixed",
            "retrieved_at_utc": snapshot.get("retrieved_at_utc"),
        })

    peer_results = compare_companies(
        records,
        minimum_peer_count=int(config.get("minimum_peer_count", 5)),
        minimum_dimensions=int(config.get("minimum_peer_dimensions", 3)),
    )
    peer_by_ticker = {item["ticker"]: item for item in peer_results}
    summary_rows = []
    company_reports = {}
    for record in records:
        ticker = record["ticker"]
        filters = apply_fundamental_filters(record, config.get("filters", {}))
        peer = peer_by_ticker[ticker]
        company_reports[ticker] = build_company_research_report(record, peer, filters)
        summary_rows.append({
            "ticker": ticker,
            "company_name": record["company_name"],
            "sector": record["sector"],
            "industry": record["industry"],
            "statement_basis": record["statement_basis"],
            "peer_group": peer["peer_group"],
            "peer_count": peer["peer_count"],
            "peer_rank": peer["peer_rank"],
            "peer_score": peer["peer_score"],
            "peer_classification": peer["classification"],
            "peer_dimension_coverage_pct": peer["dimension_coverage_pct"],
            "filter_status": filters["filter_status"],
            "eligible_under_configured_filters": filters["eligible_under_configured_filters"],
            "revenue_cagr_3y": record["metrics"].get("revenue_cagr_3y"),
            "pat_cagr_3y": record["metrics"].get("pat_cagr_3y"),
            "roe": record["metrics"].get("roe"),
            "operating_margin": record["metrics"].get("operating_margin"),
            "debt_to_equity": record["metrics"].get("debt_to_equity"),
            "trailing_pe": record["metrics"].get("trailing_pe"),
            "price_to_book": record["metrics"].get("price_to_book"),
        })

    timestamp = datetime.now(UTC).isoformat()
    payload = {
        "run_timestamp_utc": timestamp,
        "provider": "yfinance_archived_fundamental_snapshots",
        "tickers_analysed": len(records),
        "minimum_peer_count": int(config.get("minimum_peer_count", 5)),
        "minimum_peer_dimensions": int(config.get("minimum_peer_dimensions", 3)),
        "errors": errors,
        "results": company_reports,
        "limitations": [
            "Peer universe contains only tickers with saved snapshots, not verified complete NSE coverage.",
            "Yahoo Finance sector/industry labels and reported ratios may be incomplete or inconsistent.",
            "No company is ranked against another sector; sector fallback is used only when enough peers exist.",
            "Historical statement publication dates are unavailable; this is not point-in-time analysis.",
            "Provider statement basis may be unknown. Mixed basis metrics are withheld.",
            "No governance assessment is inferred from absent data.",
        ],
    }
    (report_dir / "fundamental_peer_screen.json").write_text(
        json.dumps(_json_safe(payload), indent=2, allow_nan=False), encoding="utf-8"
    )
    pd.DataFrame(summary_rows).to_csv(report_dir / "fundamental_peer_screen.csv", index=False)
    company_dir = report_dir / "company_reports"
    company_dir.mkdir(parents=True, exist_ok=True)
    for ticker, report in company_reports.items():
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker)
        (company_dir / f"{safe}.json").write_text(
            json.dumps(_json_safe(report), indent=2, allow_nan=False), encoding="utf-8"
        )
    print(json.dumps({"tickers_analysed": len(records), "peer_groups_available": sum(x["peer_count"] > 0 for x in peer_results), "errors": len(errors), "report_dir": str(report_dir)}, indent=2))


if __name__ == "__main__":
    main()
