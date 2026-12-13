import json
from pathlib import Path

import pytest

from nse_equity_research.common.persistence_dry_run import (
    create_fixture,
    recover_and_update,
    verify_receipt,
)


def test_synthetic_snapshot_recovers_on_clean_workspace_and_receipt_verifies(tmp_path: Path):
    snapshot = tmp_path / "branch" / "research-state.zip"
    created = create_fixture(snapshot)
    assert created["status"] == "created"
    assert created["test_only"] is True
    assert created["file_count"] == 3

    receipt = tmp_path / "branch" / "recovery-receipt.json"
    recovered = recover_and_update(snapshot, tmp_path / "fresh-runner", receipt, "12345", "2")
    assert recovered["monthly_ledger_preserved"] is True
    assert recovered["dashboard_payload_preserved"] is True
    assert len(recovered["restored_paths"]) == 3

    verified = verify_receipt(snapshot, receipt, "12345", "2")
    assert verified["status"] == "fresh_runner_recovery_verified"


def test_receipt_rejects_wrong_run_id(tmp_path: Path):
    snapshot = tmp_path / "research-state.zip"
    create_fixture(snapshot)
    receipt = tmp_path / "recovery-receipt.json"
    recover_and_update(snapshot, tmp_path / "recovered", receipt, "12345")
    with pytest.raises(RuntimeError, match="run ID"):
        verify_receipt(snapshot, receipt, "99999")


def test_receipt_rejects_modified_snapshot(tmp_path: Path):
    snapshot = tmp_path / "research-state.zip"
    create_fixture(snapshot)
    receipt = tmp_path / "recovery-receipt.json"
    recover_and_update(snapshot, tmp_path / "recovered", receipt, "12345")
    snapshot.write_bytes(snapshot.read_bytes() + b"tampered")
    with pytest.raises(RuntimeError, match="Snapshot checksum changed"):
        verify_receipt(snapshot, receipt, "12345")


def test_dry_run_fixtures_are_synthetic_and_never_use_production_paths():
    from nse_equity_research.common.persistence_dry_run import FIXTURES

    assert set(FIXTURES) == {
        "data/reports/dry_run_report.json",
        "data/persistence/monthly_usage.json",
        "dashboard/data/dashboard.json",
    }
    assert all("SYNTHETIC" in value or "test_only" in value or "DRY_RUN_ONLY" in value
               for value in FIXTURES.values())
    assert not any("raw/" in path or "historical/" in path or "database/" in path
                   for path in FIXTURES)


def test_github_integration_workflow_requires_confirmation_and_verified_cleanup():
    workflow = Path(__file__).parents[1] / ".github/workflows/persistence-integration-dry-run.yml"
    content = workflow.read_text(encoding="utf-8")
    assert "RUN_SYNTHETIC_PERSISTENCE_TEST" in content
    assert "contents: write" in content
    assert "persistence-dry-run-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}" in content
    assert "marker.get('test_only') is not True" in content
    assert "git push origin --delete \"$TEST_BRANCH\"" in content
    assert "Yahoo Finance requests" in content


def test_recovery_refuses_to_overwrite_nonempty_workspace(tmp_path: Path):
    snapshot = tmp_path / "research-state.zip"
    create_fixture(snapshot)
    workspace = tmp_path / "existing-workspace"
    workspace.mkdir()
    sentinel = workspace / "keep-me.txt"
    sentinel.write_text("user data", encoding="utf-8")
    with pytest.raises(RuntimeError, match="must be new or empty"):
        recover_and_update(snapshot, workspace, tmp_path / "receipt.json", "12345")
    assert sentinel.read_text(encoding="utf-8") == "user data"


def test_receipt_rejects_wrong_workflow_attempt(tmp_path: Path):
    snapshot = tmp_path / "research-state.zip"
    create_fixture(snapshot)
    receipt = tmp_path / "recovery-receipt.json"
    recover_and_update(snapshot, tmp_path / "recovered", receipt, "12345", "2")
    with pytest.raises(RuntimeError, match="run attempt"):
        verify_receipt(snapshot, receipt, "12345", "3")


def test_github_workflow_binds_cleanup_to_repository_run_and_attempt():
    workflow = Path(__file__).parents[1] / ".github/workflows/persistence-integration-dry-run.yml"
    content = workflow.read_text(encoding="utf-8")
    assert '"repository":"%s"' in content
    assert '"run_attempt":"%s"' in content
    assert "EXPECTED_REPOSITORY" in content
    assert "--run-attempt" in content


def test_receipt_rejects_incomplete_file_count(tmp_path: Path):
    snapshot = tmp_path / "research-state.zip"
    create_fixture(snapshot)
    receipt = tmp_path / "recovery-receipt.json"
    recover_and_update(snapshot, tmp_path / "recovered", receipt, "12345", "1")
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    payload["restored_file_count"] = 1
    receipt.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(RuntimeError, match="file count"):
        verify_receipt(snapshot, receipt, "12345", "1")
