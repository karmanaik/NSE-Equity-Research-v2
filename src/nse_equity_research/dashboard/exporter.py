"""Build a safe, static JSON payload from the project's existing research reports."""
from __future__ import annotations

import ast
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd


def _safe(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _parse_nested(value: Any) -> Any:
    if not isinstance(value, str) or not value.strip():
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        try:
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return value


def _read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    frame = pd.read_csv(path)
    rows = frame.to_dict(orient="records")
    for row in rows:
        for key, value in list(row.items()):
            if key in {"strategies", "risk_levels", "components", "metric_percentiles", "dimension_scores"}:
                row[key] = _parse_nested(value)
        for key, value in list(row.items()):
            row[key] = _safe(value)
    return rows


def _technical_rows(reports_dir: Path) -> list[dict[str, Any]]:
    rows = _read_csv(reports_dir / "technical_screen_latest.csv")
    normalized = []
    for row in rows:
        normalized.append({
            "ticker": row.get("ticker"),
            "symbol": row.get("symbol") or row.get("ticker"),
            "as_of": row.get("as_of"),
            "score": row.get("score"),
            "classification": row.get("classification"),
            "score_coverage_pct": row.get("score_coverage_pct"),
            "latest_close": row.get("latest_close"),
            "latest_rsi_14": row.get("latest_rsi_14"),
            "latest_atr_pct": row.get("latest_atr_pct"),
            "stock_return_63d_pct": row.get("stock_return_63d_pct"),
            "active_strategy_count": row.get("active_strategy_count"),
            "strategies": row.get("strategies") if isinstance(row.get("strategies"), dict) else {},
            "risk_levels": row.get("risk_levels") if isinstance(row.get("risk_levels"), dict) else {},
            "warning": row.get("warning"),
        })
    return normalized


def _fundamental_rows(reports_dir: Path) -> list[dict[str, Any]]:
    peer_rows = _read_csv(reports_dir / "fundamental_peer_screen.csv")
    if peer_rows:
        return [{
            "ticker": row.get("ticker"),
            "company_name": row.get("company_name"),
            "sector": row.get("sector"),
            "industry": row.get("industry"),
            "statement_basis": row.get("statement_basis"),
            "peer_group": row.get("peer_group"),
            "peer_count": row.get("peer_count"),
            "peer_rank": row.get("peer_rank"),
            "peer_score": row.get("peer_score"),
            "peer_classification": row.get("peer_classification"),
            "peer_dimension_coverage_pct": row.get("peer_dimension_coverage_pct"),
            "filter_status": row.get("filter_status"),
            "eligible_under_configured_filters": row.get("eligible_under_configured_filters"),
            "revenue_cagr_3y": row.get("revenue_cagr_3y"),
            "pat_cagr_3y": row.get("pat_cagr_3y"),
            "roe": row.get("roe"),
            "operating_margin": row.get("operating_margin"),
            "debt_to_equity": row.get("debt_to_equity"),
            "trailing_pe": row.get("trailing_pe"),
            "price_to_book": row.get("price_to_book"),
        } for row in peer_rows]

    # Fallback to the earlier standalone fundamental report when the peer screen
    # has not been generated yet. No unavailable values are inferred.
    path = reports_dir / "fundamental_analysis.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = []
    for result in payload.get("results", []):
        metrics = result.get("metrics") or {}
        scoring = result.get("scoring") or {}
        quality = result.get("data_quality") or {}
        rows.append({
            "ticker": result.get("ticker"),
            "company_name": result.get("company_name"),
            "sector": (result.get("sector_analysis") or {}).get("sector"),
            "industry": None,
            "statement_basis": result.get("statement_basis", "unknown"),
            "peer_group": None,
            "peer_count": None,
            "peer_rank": None,
            "peer_score": None,
            "peer_classification": None,
            "peer_dimension_coverage_pct": None,
            "filter_status": "NOT_AVAILABLE",
            "eligible_under_configured_filters": None,
            "revenue_cagr_3y": metrics.get("revenue_cagr_3y"),
            "pat_cagr_3y": metrics.get("pat_cagr_3y"),
            "roe": metrics.get("roe"),
            "operating_margin": metrics.get("operating_margin"),
            "debt_to_equity": metrics.get("debt_to_equity"),
            "trailing_pe": metrics.get("trailing_pe"),
            "price_to_book": metrics.get("price_to_book"),
            "fundamental_score": scoring.get("overall_score"),
            "fundamental_classification": scoring.get("classification"),
            "data_quality_grade": quality.get("grade"),
        })
    return rows


def build_dashboard_payload(reports_dir: str | Path, output_path: str | Path) -> dict[str, Any]:
    reports = Path(reports_dir)
    technical = _technical_rows(reports)
    fundamental = _fundamental_rows(reports)

    technical_run = {}
    run_path = reports / "technical_screen_run.json"
    if run_path.exists():
        try:
            technical_run = json.loads(run_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            technical_run = {"status": "unreadable_run_metadata"}

    fundamental_run = {}
    fundamental_path = reports / "fundamental_peer_screen.json"
    if not fundamental_path.exists():
        fundamental_path = reports / "fundamental_analysis.json"
    if fundamental_path.exists():
        try:
            fundamental_run = json.loads(fundamental_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            fundamental_run = {"status": "unreadable_run_metadata"}

    fundamental_run.pop("results", None)

    payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "provider": "Yahoo Finance via yfinance",
        "scope_notice": "The current candidate universe is not a verified complete list of NSE equities.",
        "technical": {
            "run": _safe(technical_run),
            "rows": technical,
            "source_file": "technical_screen_latest.csv",
        },
        "fundamental": {
            "run": _safe(fundamental_run),
            "rows": fundamental,
            "source_file": "fundamental_peer_screen.csv or fundamental_analysis.json",
        },
        "limitations": [
            "Research dashboard only; no broker connection or order placement.",
            "Yahoo Finance data may be incomplete, revised, delayed or inconsistently classified.",
            "Universe coverage is limited to supplied and successfully processed ticker candidates.",
            "Fundamental publication-time data is not reliably available; historical point-in-time claims are unsupported.",
            "Missing values are unknown and are never interpreted as zero or positive evidence.",
            "Technical and fundamental scores are research prototypes, not validated investment recommendations.",
        ],
    }
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(_safe(payload), indent=2, allow_nan=False), encoding="utf-8")
    return payload
