import json

import pandas as pd

from nse_equity_research.common.pipeline_integrity import audit_research_pipeline
from nse_equity_research.dashboard.exporter import build_dashboard_payload


def test_pipeline_audit_fails_closed_for_empty_or_missing_stage_outputs(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    dashboard = tmp_path / "dashboard.json"
    dashboard.write_text(json.dumps({"schema_version": "1.0.0", "technical": {"rows": []},
                                     "fundamental": {"rows": []}}))
    result = audit_research_pipeline(reports, dashboard)
    assert result["overall_status"] == "INCOMPLETE"
    assert result["network_access"] is False
    assert result["yahoo_requests"] == 0


def test_pipeline_audit_passes_only_when_both_research_stages_and_dashboard_exist(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    pd.DataFrame([{"ticker": "ABC.NS"}]).to_csv(reports / "technical_screen_latest.csv", index=False)
    (reports / "technical_screen_run.json").write_text(json.dumps({"successful": 1}))
    pd.DataFrame([{"ticker": "XYZ.NS"}]).to_csv(reports / "fundamental_peer_screen.csv", index=False)
    (reports / "fundamental_peer_screen.json").write_text(json.dumps({"tickers_analysed": 1}))
    dashboard_path = tmp_path / "dashboard.json"
    build_dashboard_payload(reports, dashboard_path)
    result = audit_research_pipeline(reports, dashboard_path)
    assert result["overall_status"] == "PASS"
    assert all(item["status"] == "PASS" for item in result["checks"])


def test_pipeline_audit_detects_duplicate_tickers(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    pd.DataFrame([{"ticker": "ABC.NS"}, {"ticker": "ABC.NS"}]).to_csv(
        reports / "technical_screen_latest.csv", index=False
    )
    (reports / "technical_screen_run.json").write_text(json.dumps({"successful": 2}))
    result = audit_research_pipeline(reports, tmp_path / "missing-dashboard.json")
    technical = next(item for item in result["checks"] if item["stage"] == "technical")
    assert "DUPLICATE_TICKERS" in technical["issues"]
    assert result["overall_status"] == "INCOMPLETE"
