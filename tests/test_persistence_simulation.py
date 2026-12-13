from nse_equity_research.common.persistence_simulation import run_simulation
from nse_equity_research.common.snapshots import DEFAULT_INCLUDE


def test_default_snapshot_includes_processed_and_monthly_ledger():
    assert "data/processed" in DEFAULT_INCLUDE
    assert "data/persistence" in DEFAULT_INCLUDE


def test_three_ephemeral_runner_persistence_simulation(tmp_path):
    result = run_simulation(tmp_path / "simulation")
    assert result["simulation"] == "passed"
    assert result["runner_workspaces"] == 3
    assert result["monthly_ledger_runs_after_restore"] == 2
    assert result["market_data_update_survived"] is True
    assert result["all_final_file_checksums_match"] is True
    assert result["external_services_used"] is False
