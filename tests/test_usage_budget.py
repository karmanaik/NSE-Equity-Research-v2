from datetime import UTC, datetime

import pytest

from nse_equity_research.common.usage_budget import (
    directory_size_bytes,
    finish_run,
    monthly_report,
    preflight,
)

NOW = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
LIMITS = {
    "max_runs_per_month": 2,
    "max_reserved_minutes_per_month": 30,
    "reserved_minutes_per_run": 15,
    "max_snapshot_mb": 10,
    "max_persistence_branch_mb": 20,
    "warning_percent": 80,
}


def test_preflight_reserves_run_and_resets_by_month(tmp_path):
    ledger = tmp_path / "usage.json"
    first = preflight(ledger, LIMITS, now=NOW)
    assert first["allowed"] is True
    assert first["run_id"] == "2026-12-01"
    second = preflight(ledger, LIMITS, now=NOW)
    assert second["run_id"] == "2026-12-02"
    with pytest.raises(RuntimeError, match="run limit"):
        preflight(ledger, LIMITS, now=NOW)
    # 18:00 UTC on Dec 31 is still 23:30 on Dec 31 in India; the
    # accounting month changes after midnight IST.
    boundary_ledger = tmp_path / "boundary-usage.json"
    india_december = preflight(boundary_ledger, LIMITS, now=datetime(2026, 12, 31, 18, 0, tzinfo=UTC))
    assert india_december["run_id"] == "2026-12-01"
    india_january = preflight(boundary_ledger, LIMITS, now=datetime(2027, 1, 1, 18, 30, tzinfo=UTC))
    assert india_january["run_id"] == "2027-01-01"


def test_finish_reconciles_reservation_and_records_failure(tmp_path):
    ledger = tmp_path / "usage.json"
    run = preflight(ledger, LIMITS, now=NOW)
    result = finish_run(ledger, run["run_id"], 8.5, 1024, False, LIMITS, now=NOW)
    assert result["status"] == "failed"
    report = monthly_report(ledger, "2026-12", LIMITS)
    assert report["actual_minutes"] == 8.5
    assert report["reserved_minutes"] == 0
    assert report["runs_failed"] == 1


def test_branch_storage_ceiling_blocks_run(tmp_path):
    ledger = tmp_path / "usage.json"
    with pytest.raises(RuntimeError, match="Persistence branch budget"):
        preflight(ledger, LIMITS, persistence_size_bytes=21 * 1024 * 1024, now=NOW)


def test_monthly_runtime_ceiling_blocks_reservation(tmp_path):
    ledger = tmp_path / "usage.json"
    preflight(ledger, LIMITS, now=NOW)
    with pytest.raises(RuntimeError, match="runtime budget"):
        preflight(ledger, {**LIMITS, "reserved_minutes_per_run": 16}, now=NOW)


def test_directory_size_is_scoped(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.bin").write_bytes(b"12345")
    assert directory_size_bytes(["data"], tmp_path) == 5
    with pytest.raises(ValueError):
        directory_size_bytes(["../outside"], tmp_path)


def test_warning_threshold_is_reported(tmp_path):
    ledger = tmp_path / "usage.json"
    first = preflight(ledger, LIMITS, now=NOW)
    assert first["warnings"] == []
    second = preflight(ledger, LIMITS, now=NOW)
    assert any("run count" in warning for warning in second["warnings"])
    report = monthly_report(ledger, "2026-12", LIMITS)
    assert report["warnings"]


def test_naive_timestamp_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="timezone-aware"):
        preflight(tmp_path / "usage.json", LIMITS, now=datetime(2026, 12, 9, 10, 0))


def test_default_six_run_monthly_ceiling_blocks_seventh(tmp_path):
    ledger = tmp_path / "default-usage.json"
    for _ in range(6):
        preflight(ledger, now=NOW)
    with pytest.raises(RuntimeError, match="Monthly run limit"):
        preflight(ledger, now=NOW)
