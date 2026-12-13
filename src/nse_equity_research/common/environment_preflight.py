"""Offline environment and release preflight checks.

This module performs no Yahoo Finance requests and does not reserve or mutate
monthly usage. It verifies that a runner is ready before the budget gate opens.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
import platform
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[3]
REQUIRED_DISTRIBUTIONS = {
    "yfinance": "yfinance",
    "pandas": "pandas",
    "numpy": "numpy",
    "duckdb": "duckdb",
    "pyarrow": "pyarrow",
    "PyYAML": "yaml",
    "pydantic": "pydantic",
    "requests": "requests",
}
CANDIDATE_COLUMNS = {"symbol", "company_name", "yahoo_ticker", "exchange", "verification_status"}
ACTIVE_COLUMNS = {
    "symbol", "company_name", "yahoo_ticker", "exchange", "verification_status",
    "sector", "industry", "sector_model", "promoted_at_utc", "approved_by",
}


def _check(name: str, passed: bool, detail: str, critical: bool = True) -> dict[str, Any]:
    return {"name": name, "status": "passed" if passed else "failed",
            "critical": critical, "detail": detail}


def build_environment_report(root: str | Path = ROOT, mode: str = "candidate_verification") -> dict[str, Any]:
    """Return a read-only readiness report for the selected workflow mode."""
    base = Path(root).resolve()
    if mode not in {"candidate_verification", "research_pipeline"}:
        raise ValueError("mode must be candidate_verification or research_pipeline")

    checks: list[dict[str, Any]] = []
    py = platform.python_version_tuple()
    supported_python = (int(py[0]), int(py[1])) in {(3, 11), (3, 12), (3, 13)}
    checks.append(_check("python_version", supported_python,
                         f"Detected Python {platform.python_version()}; supported versions are 3.11, 3.12 and 3.13."))

    versions: dict[str, str] = {}
    missing: list[str] = []
    for distribution, module in REQUIRED_DISTRIBUTIONS.items():
        try:
            spec = importlib.util.find_spec(module)
            version = importlib.metadata.version(distribution)
            if spec is None:
                raise ModuleNotFoundError(module)
            versions[distribution] = version
        except (importlib.metadata.PackageNotFoundError, ModuleNotFoundError, ValueError):
            missing.append(distribution)
    checks.append(_check("required_dependencies", not missing,
                         "All required distributions are installed." if not missing
                         else "Missing distributions: " + ", ".join(missing)))

    yahoo_ok = False
    yahoo_detail = "yfinance import was not attempted because the distribution is missing."
    if "yfinance" in versions:
        try:
            yf = importlib.import_module("yfinance")
            yahoo_ok = callable(getattr(yf, "Ticker", None))
            yahoo_detail = f"yfinance {versions['yfinance']} imported; Ticker factory " + ("available." if yahoo_ok else "missing.")
        except Exception as exc:  # Import-time native/runtime issues must be surfaced before budget reservation.  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            yahoo_detail = f"yfinance import failed: {type(exc).__name__}: {exc}"
    checks.append(_check("yahoo_client_import", yahoo_ok, yahoo_detail))

    config_files = sorted((base / "config").glob("*.yaml"))
    config_errors: list[str] = []
    for path in config_files:
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            config_errors.append(f"{path.name}: {exc}")
    checks.append(_check("yaml_configuration", bool(config_files) and not config_errors,
                         f"Parsed {len(config_files)} YAML files." if config_files and not config_errors
                         else "; ".join(config_errors) or "No YAML configuration files found."))

    candidate_path = base / "config/yahoo_ticker_candidates.csv"
    candidate_ok = False
    candidate_detail = "Candidate file is missing."
    candidate_count = 0
    if candidate_path.exists():
        try:
            frame = pd.read_csv(candidate_path, dtype=str).fillna("")
            absent = sorted(CANDIDATE_COLUMNS - set(frame.columns))
            candidate_count = len(frame)
            tickers = frame.get("yahoo_ticker", pd.Series(dtype=str)).astype(str).str.strip().str.upper()
            exchanges = frame.get("exchange", pd.Series(dtype=str)).astype(str).str.strip().str.upper()
            invalid = int((~tickers.str.endswith(".NS")).sum()) + int((exchanges != "NSE").sum())
            duplicates = int(tickers.duplicated().sum())
            candidate_ok = not absent and candidate_count > 0 and invalid == 0 and duplicates == 0
            candidate_detail = (f"{candidate_count} candidate rows; no duplicate tickers or invalid NSE/.NS rows."
                                if candidate_ok else
                                f"Missing columns={absent}; rows={candidate_count}; invalid rows={invalid}; duplicate tickers={duplicates}.")
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            candidate_detail = f"Candidate CSV could not be parsed: {type(exc).__name__}: {exc}"
    checks.append(_check("candidate_universe_file", candidate_ok, candidate_detail))

    active_path = base / "config/universe_active.csv"
    active_ok = False
    active_count = 0
    active_detail = "Active universe file is missing."
    if active_path.exists():
        try:
            active = pd.read_csv(active_path, dtype=str).fillna("")
            absent = sorted(ACTIVE_COLUMNS - set(active.columns))
            active_count = len(active)
            active_ok = not absent
            active_detail = (f"Active-universe schema valid; {active_count} approved rows present."
                             if active_ok else f"Missing active-universe columns: {absent}")
        except pd.errors.EmptyDataError:
            active_detail = "Active-universe file is empty or has no header."
    checks.append(_check("active_universe_schema", active_ok, active_detail))
    if mode == "research_pipeline":
        checks.append(_check("active_universe_populated", active_ok and active_count > 0,
                             f"Research pipeline requires at least one approved row; found {active_count}."))

    budget_path = base / "config/usage_budget.yaml"
    ledger_path = base / "data/persistence/monthly_usage.json"
    budget_ok = False
    budget_detail = "Budget configuration or usage ledger is missing."
    try:
        budget_cfg = yaml.safe_load(budget_path.read_text(encoding="utf-8")) or {}
        ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {"months": {}}
        required_limits = {"max_runs_per_month", "max_reserved_minutes_per_month", "reserved_minutes_per_run"}
        missing_limits = sorted(required_limits - set(budget_cfg))
        valid_ledger = isinstance(ledger, dict) and isinstance(ledger.get("months", {}), dict)
        budget_ok = not missing_limits and valid_ledger
        budget_detail = ("Budget configuration and usage ledger are readable; preflight did not modify either."
                         if budget_ok else f"Missing limits={missing_limits}; ledger_structure_valid={valid_ledger}.")
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        budget_detail = f"Budget state could not be read: {type(exc).__name__}: {exc}"
    checks.append(_check("budget_state_readable", budget_ok, budget_detail))

    failed_critical = [item for item in checks if item["critical"] and item["status"] != "passed"]
    return {
        "mode": mode,
        "status": "ready" if not failed_critical else "blocked",
        "provider": "Yahoo Finance via yfinance",
        "network_requests_made": 0,
        "budget_reserved": False,
        "checks": checks,
        "candidate_count": candidate_count,
        "active_universe_count": active_count,
        "installed_versions": versions,
        "failed_critical_checks": [item["name"] for item in failed_critical],
        "scope_note": "Offline environment checks only; this does not verify Yahoo availability, ticker identity, current NSE listing, or market-data quality.",
    }
