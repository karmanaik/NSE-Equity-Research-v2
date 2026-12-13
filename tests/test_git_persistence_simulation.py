import shutil

import pytest

from nse_equity_research.common.git_persistence_simulation import run_git_simulation
from nse_equity_research.common.persistence_publish import prepare_publication


@pytest.mark.skipif(shutil.which("git") is None, reason="Git executable is required")
def test_local_git_remote_persistence_round_trip(tmp_path):
    result = run_git_simulation(tmp_path / "git-simulation")
    assert result["simulation"] == "passed"
    assert result["fresh_runner_restores"] == 2
    assert result["updated_market_data_survived"] is True
    assert result["failed_run_preserved_last_good_data"] is True
    assert result["failed_run_ledger_was_retained"] is True
    assert result["github_remote_tested"] is False


def test_failed_publication_preserves_previous_state_and_updates_ledger(tmp_path):
    current, previous, output = (tmp_path / name for name in ("current", "previous", "output"))
    (current / "data/raw").mkdir(parents=True)
    (current / "data/persistence").mkdir(parents=True)
    (previous / "data/raw").mkdir(parents=True)
    (previous / "data/persistence").mkdir(parents=True)
    (previous / "data/raw/prices.csv").write_text("GOOD\n")
    (current / "data/raw/prices.csv").write_text("PARTIAL\n")
    (current / "data/persistence/monthly_usage.json").write_text('{"runs": 2}')
    result = prepare_publication(current, previous, output, False)
    assert result["mode"] == "ledger_only_preserve_last_good_state"
    assert (output / "data/raw/prices.csv").read_text() == "GOOD\n"
    assert (output / "data/persistence/monthly_usage.json").read_text() == '{"runs": 2}'
