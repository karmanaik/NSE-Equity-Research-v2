from __future__ import annotations

import json
from pathlib import Path

import pytest

from nse_equity_research.common import environment_preflight as preflight


def _project(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / "data/persistence").mkdir(parents=True)
    (tmp_path / "config/example.yaml").write_text("enabled: true\n", encoding="utf-8")
    (tmp_path / "config/yahoo_ticker_candidates.csv").write_text(
        "symbol,company_name,yahoo_ticker,exchange,verification_status,notes\n"
        "ABC,Example Ltd,ABC.NS,NSE,candidate,test\n", encoding="utf-8"
    )
    (tmp_path / "config/universe_active.csv").write_text(
        "symbol,company_name,yahoo_ticker,exchange,verification_status,sector,industry,sector_model,promoted_at_utc,approved_by\n",
        encoding="utf-8"
    )
    (tmp_path / "config/usage_budget.yaml").write_text(
        "max_runs_per_month: 6\nmax_reserved_minutes_per_month: 90\nreserved_minutes_per_run: 15\n",
        encoding="utf-8"
    )
    (tmp_path / "data/persistence/monthly_usage.json").write_text(
        json.dumps({"schema_version": "1.0.0", "months": {}}), encoding="utf-8"
    )
    return tmp_path


def _mock_dependencies(monkeypatch: pytest.MonkeyPatch, *, include_yfinance: bool = True) -> None:
    monkeypatch.setattr(preflight.platform, "python_version_tuple", lambda: ("3", "12", "0"))
    monkeypatch.setattr(preflight.platform, "python_version", lambda: "3.12.0")
    names = dict(preflight.REQUIRED_DISTRIBUTIONS)
    if not include_yfinance:
        names.pop("yfinance")
    monkeypatch.setattr(preflight.importlib.util, "find_spec", lambda name: object() if name in names.values() else None)
    monkeypatch.setattr(preflight.importlib.metadata, "version", lambda name: "1.2.3")
    class YahooClient:
        def __init__(self, ticker: str):
            self.ticker = ticker
    class YahooModule:
        Ticker = YahooClient
    monkeypatch.setattr(preflight.importlib, "import_module", lambda name: YahooModule() if name == "yfinance" else __import__(name))


def test_candidate_mode_ready_without_mutating_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    _mock_dependencies(monkeypatch)
    ledger = root / "data/persistence/monthly_usage.json"
    before = ledger.read_bytes()
    report = preflight.build_environment_report(root, "candidate_verification")
    assert report["status"] == "ready"
    assert report["network_requests_made"] == 0
    assert report["budget_reserved"] is False
    assert report["candidate_count"] == 1
    assert ledger.read_bytes() == before


def test_missing_yfinance_blocks_before_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    _mock_dependencies(monkeypatch, include_yfinance=False)
    report = preflight.build_environment_report(root, "candidate_verification")
    assert report["status"] == "blocked"
    assert "required_dependencies" in report["failed_critical_checks"]
    assert "yahoo_client_import" in report["failed_critical_checks"]


def test_research_mode_requires_populated_active_universe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    _mock_dependencies(monkeypatch)
    report = preflight.build_environment_report(root, "research_pipeline")
    assert report["status"] == "blocked"
    assert "active_universe_populated" in report["failed_critical_checks"]


def test_invalid_candidate_rows_block_preflight(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    (root / "config/yahoo_ticker_candidates.csv").write_text(
        "symbol,company_name,yahoo_ticker,exchange,verification_status,notes\n"
        "ABC,Example Ltd,ABC,NSE,candidate,test\n", encoding="utf-8"
    )
    _mock_dependencies(monkeypatch)
    report = preflight.build_environment_report(root, "candidate_verification")
    assert report["status"] == "blocked"
    assert "candidate_universe_file" in report["failed_critical_checks"]



def test_python_313_is_in_supported_runtime_range(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _project(tmp_path)
    _mock_dependencies(monkeypatch)
    monkeypatch.setattr(preflight.platform, "python_version_tuple", lambda: ("3", "13", "0"))
    monkeypatch.setattr(preflight.platform, "python_version", lambda: "3.13.0")
    report = preflight.build_environment_report(root, "candidate_verification")
    python_check = next(item for item in report["checks"] if item["name"] == "python_version")
    assert python_check["status"] == "passed"
