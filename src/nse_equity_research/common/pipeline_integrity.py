"""Fail-closed checks for consistency between research reports and dashboard exports."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, "MISSING_ARTIFACT"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, "INVALID_JSON"
    if not isinstance(value, dict):
        return None, "INVALID_ROOT_TYPE"
    return value, None


def _read_tickers(path: Path) -> tuple[list[str], str | None]:
    if not path.exists():
        return [], "MISSING_ARTIFACT"
    try:
        frame = pd.read_csv(path)
    except Exception as exc:  # pandas exposes multiple parser/IO exception types  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        return [], f"CSV_READ_ERROR:{type(exc).__name__}"
    if "ticker" not in frame.columns:
        return [], "MISSING_TICKER_COLUMN"
    tickers = [str(value).strip().upper() for value in frame["ticker"].dropna()]
    if any(not value for value in tickers):
        return tickers, "BLANK_TICKER"
    if len(tickers) != len(set(tickers)):
        return tickers, "DUPLICATE_TICKERS"
    return tickers, None


def audit_research_pipeline(reports_dir: str | Path, dashboard_path: str | Path) -> dict[str, Any]:
    """Audit available stage outputs without network access or changing source reports."""
    reports = Path(reports_dir)
    dashboard = Path(dashboard_path)
    checks: list[dict[str, Any]] = []

    technical_path = reports / "technical_screen_latest.csv"
    technical_run, technical_run_error = _read_json(reports / "technical_screen_run.json")
    technical_tickers, technical_error = _read_tickers(technical_path)
    technical_status = "PASS" if technical_run is not None and technical_error is None else "INCOMPLETE"
    checks.append({"stage": "technical", "status": technical_status,
                   "row_count": len(technical_tickers),
                   "issues": [x for x in (technical_run_error, technical_error) if x]})

    fundamental_csv = reports / "fundamental_peer_screen.csv"
    fundamental_json, fundamental_json_error = _read_json(reports / "fundamental_peer_screen.json")
    if not fundamental_csv.exists():
        fundamental_csv = reports / "fundamental_screen.csv"
    fundamental_tickers, fundamental_error = _read_tickers(fundamental_csv)
    if fundamental_json is None:
        fundamental_json, fallback_error = _read_json(reports / "fundamental_analysis.json")
    else:
        fallback_error = None
    fundamental_status = "PASS" if fundamental_json is not None and fundamental_error is None else "INCOMPLETE"
    checks.append({"stage": "fundamental", "status": fundamental_status,
                   "row_count": len(fundamental_tickers),
                   "issues": [x for x in (fundamental_json_error, fallback_error, fundamental_error) if x]})

    dashboard_payload, dashboard_error = _read_json(dashboard)
    dashboard_status = "INCOMPLETE"
    dashboard_issues = [dashboard_error] if dashboard_error else []
    if dashboard_payload is not None:
        if dashboard_payload.get("schema_version") != "1.0.0":
            dashboard_issues.append("UNSUPPORTED_DASHBOARD_SCHEMA")
        for section in ("technical", "fundamental"):
            if not isinstance(dashboard_payload.get(section), dict) or not isinstance(
                dashboard_payload[section].get("rows"), list
            ):
                dashboard_issues.append(f"INVALID_{section.upper()}_SECTION")
        if not dashboard_issues:
            dashboard_status = "PASS"
    checks.append({"stage": "dashboard", "status": dashboard_status,
                   "technical_rows": len((dashboard_payload or {}).get("technical", {}).get("rows", []))
                   if isinstance((dashboard_payload or {}).get("technical"), dict) else 0,
                   "fundamental_rows": len((dashboard_payload or {}).get("fundamental", {}).get("rows", []))
                   if isinstance((dashboard_payload or {}).get("fundamental"), dict) else 0,
                   "issues": dashboard_issues})

    # Empty datasets are valid states but not evidence that a live research run succeeded.
    nonempty_stage_count = sum(
        check.get("row_count", 0) > 0 for check in checks if check["stage"] in {"technical", "fundamental"}
    )
    overall = "PASS" if all(item["status"] == "PASS" for item in checks) and nonempty_stage_count == 2 else "INCOMPLETE"
    return {
        "audit_version": "1.0.0",
        "overall_status": overall,
        "network_access": False,
        "yahoo_requests": 0,
        "checks": checks,
        "limitations": [
            "This audit checks artifact structure and stage presence, not market-data correctness.",
            "An empty research universe or empty report is not considered a successful end-to-end run.",
            "Technical and fundamental outputs remain separate; no combined score is created.",
        ],
    }
