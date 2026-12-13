import json
from pathlib import Path

import pandas as pd

from nse_equity_research.dashboard.exporter import build_dashboard_payload


def test_dashboard_exporter_preserves_missing_values_and_nested_technical_data(tmp_path: Path):
    reports = tmp_path / "reports"
    reports.mkdir()
    pd.DataFrame([{
        "ticker": "ABC.NS", "symbol": "ABC", "as_of": "2026-12-08",
        "score": 76, "classification": "BUY_CANDIDATE", "score_coverage_pct": 100,
        "latest_close": 125.5, "latest_rsi_14": 61.2, "latest_atr_pct": 2.4,
        "stock_return_63d_pct": 9.2, "active_strategy_count": 1,
        "strategies": "{'momentum_breakout': True, 'trend_continuation': False}",
        "risk_levels": "{'reference_close': 125.5, 'stop_loss_reference': 118.0}",
    }]).to_csv(reports / "technical_screen_latest.csv", index=False)
    (reports / "technical_screen_run.json").write_text(json.dumps({"successful": 1, "failed": 0}))

    payload = build_dashboard_payload(reports, tmp_path / "dashboard" / "dashboard.json")
    row = payload["technical"]["rows"][0]
    assert row["ticker"] == "ABC.NS"
    assert row["strategies"]["momentum_breakout"] is True
    assert row["risk_levels"]["stop_loss_reference"] == 118.0
    assert payload["fundamental"]["rows"] == []
    saved = json.loads((tmp_path / "dashboard" / "dashboard.json").read_text())
    assert saved["schema_version"] == "1.0.0"


def test_dashboard_exporter_uses_peer_fundamental_csv_and_keeps_nulls(tmp_path: Path):
    reports = tmp_path / "reports"
    reports.mkdir()
    pd.DataFrame([{
        "ticker": "XYZ.NS", "company_name": "XYZ Ltd", "sector": "Industrials",
        "industry": "Machinery", "statement_basis": "unknown", "peer_group": "insufficient_peer_group",
        "peer_count": 0, "peer_rank": None, "peer_score": None,
        "peer_classification": "INSUFFICIENT_PEER_DATA", "peer_dimension_coverage_pct": 0,
        "filter_status": "NO_FILTERS_CONFIGURED", "eligible_under_configured_filters": None,
        "revenue_cagr_3y": None, "pat_cagr_3y": None, "roe": 0.15,
        "operating_margin": 0.12, "debt_to_equity": None, "trailing_pe": 22.5,
        "price_to_book": None,
    }]).to_csv(reports / "fundamental_peer_screen.csv", index=False)
    payload = build_dashboard_payload(reports, tmp_path / "dashboard.json")
    row = payload["fundamental"]["rows"][0]
    assert row["ticker"] == "XYZ.NS"
    assert row["peer_score"] is None
    assert row["revenue_cagr_3y"] is None
    assert row["roe"] == 0.15
