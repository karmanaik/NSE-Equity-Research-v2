from pathlib import Path

from nse_equity_research.release.readiness import audit_release_readiness

ROOT = Path(__file__).resolve().parents[1]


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
