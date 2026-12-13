from nse_equity_research.common.ingestion_acceptance import run_acceptance


def test_offline_ingestion_acceptance_passes(tmp_path):
    result = run_acceptance(tmp_path / "acceptance")
    assert result["status"] == "PASS"
    assert result["network_requests"] == 0
    assert result["active_universe_changed"] is False
