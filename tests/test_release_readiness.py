import shutil
from pathlib import Path

import pytest

from nse_equity_research.release.readiness import REQUIRED_FILES, audit_release_readiness

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def empty_universe_repo(tmp_path_factory, monkeypatch):
    """Audit a copy with an empty universe, whatever the real one contains."""
    copy = tmp_path_factory.mktemp("repo")
    for item in [*REQUIRED_FILES, "pyproject.toml", "src/nse_equity_research/__init__.py"]:
        target = copy / item
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / item, target)
    (copy / "config/universe_active.csv").write_text(
        "symbol,yahoo_ticker,verification_status\n", encoding="utf-8"
    )
    monkeypatch.setitem(globals(), "ROOT", copy)


def test_release_audit_separates_static_readiness_from_live_acceptance():
    result = audit_release_readiness(ROOT, python_version=(3, 12))
    assert result["static_status"] == "PASS"
    assert result["environment_status"] == "SUPPORTED"
    assert result["acceptance_status"] == "BLOCKED"
    assert result["network_requests"] == 0
    assert result["usage_budget_reserved"] is False
    assert result["active_universe_count"] == 0


def test_release_audit_accepts_python_313():
    result = audit_release_readiness(ROOT, python_version=(3, 13))
    assert result["environment_checks"]["python_runtime_supported"] is True
    assert result["environment_status"] == "SUPPORTED"
    assert result["static_status"] == "PASS"
    assert result["acceptance_status"] == "BLOCKED"


def test_release_audit_flags_python_314_as_unsupported():
    result = audit_release_readiness(ROOT, python_version=(3, 14))
    assert result["environment_checks"]["python_runtime_supported"] is False
    assert result["environment_status"] == "UNSUPPORTED"
    assert result["static_status"] == "PASS"
    assert result["acceptance_status"] == "BLOCKED"


def test_release_audit_checks_package_version_consistency():
    result = audit_release_readiness(ROOT, python_version=(3, 12))
    assert result["checks"]["package_version_consistent"] is True


def test_release_audit_recognizes_user_confirmed_persistence_workflow():
    result = audit_release_readiness(ROOT, python_version=(3, 13))
    assert result["completed_validations"]["github_actions_fresh_runner_persistence"] is True
    assert result["completed_validations"]["github_actions_run_id_recorded"] is False
    assert not any("persistence across fresh runners" in item for item in result["acceptance_blockers"])
    assert result["acceptance_status"] == "BLOCKED"


def test_release_audit_keeps_live_market_and_strategy_blockers():
    result = audit_release_readiness(ROOT, python_version=(3, 13))
    assert any("Active universe is empty" in item for item in result["acceptance_blockers"])
    assert any("Yahoo ingestion" in item for item in result["acceptance_blockers"])
    assert any("Historical strategy" in item for item in result["acceptance_blockers"])


def test_active_universe_validation_rejects_unapproved_or_duplicate_rows(tmp_path):
    from nse_equity_research.release.readiness import _active_universe_check

    path = tmp_path / "active.csv"
    path.write_text(
        "symbol,yahoo_ticker,verification_status\n"
        "ABC,ABC.NS,candidate\n"
        "ABC,ABC.NS,approved_for_research\n",
        encoding="utf-8",
    )
    schema_ok, populated, count, errors = _active_universe_check(path)
    assert schema_ok is False
    assert populated is True
    assert count == 2
    assert any("not approved_for_research" in error for error in errors)
    assert any("duplicate symbols" in error for error in errors)
    assert any("duplicate Yahoo tickers" in error for error in errors)


def test_active_universe_validation_accepts_empty_schema_but_not_as_populated(tmp_path):
    from nse_equity_research.release.readiness import _active_universe_check

    path = tmp_path / "active.csv"
    path.write_text("symbol,yahoo_ticker,verification_status\n", encoding="utf-8")
    schema_ok, populated, count, errors = _active_universe_check(path)
    assert schema_ok is True
    assert populated is False
    assert count == 0
    assert errors == []
