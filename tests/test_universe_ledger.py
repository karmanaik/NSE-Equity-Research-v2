from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.universe_ledger import reconcile_discovery_run


def _write(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def test_reconcile_tracks_first_last_seen_new_and_absent_without_delisting(tmp_path):
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    ledger = tmp_path / "ledger"
    _write(first, [
        {"symbol": "AAA", "yahoo_ticker": "AAA.NS", "company_name": "AAA Ltd", "sector": "IT"},
        {"symbol": "BBB", "yahoo_ticker": "BBB.NS", "company_name": "BBB Ltd", "sector": "Bank"},
    ])
    _write(second, [
        {"symbol": "AAA", "yahoo_ticker": "AAA.NS", "company_name": "AAA Limited", "sector": "IT"},
        {"symbol": "CCC", "yahoo_ticker": "CCC.NS", "company_name": "CCC Ltd", "sector": "Pharma"},
    ])
    t1 = datetime(2026, 12, 1, tzinfo=UTC)
    t2 = datetime(2026, 12, 2, tzinfo=UTC)
    _, r1 = reconcile_discovery_run(first, ledger, run_id="run1", observed_at=t1)
    registry, r2 = reconcile_discovery_run(second, ledger, run_id="run2", observed_at=t2)
    by_ticker = registry.set_index("yahoo_ticker")
    assert r1["new_candidates_this_run"] == 2
    assert r2["new_candidates_this_run"] == 1
    assert by_ticker.loc["AAA.NS", "first_seen_utc"] == t1.isoformat()
    assert by_ticker.loc["AAA.NS", "last_seen_utc"] == t2.isoformat()
    assert bool(by_ticker.loc["AAA.NS", "metadata_change_flag"])
    assert by_ticker.loc["BBB.NS", "candidate_status"] == "not_observed_latest_run"
    assert r2["absence_interpretation"].endswith("not_delisting_evidence")
    assert by_ticker.loc["CCC.NS", "candidate_status"] == "observed_latest_run"


def test_reconcile_is_idempotent_for_same_run_id(tmp_path):
    source = tmp_path / "discovery.csv"
    _write(source, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    ledger = tmp_path / "ledger"
    reconcile_discovery_run(source, ledger, run_id="same")
    _, report = reconcile_discovery_run(source, ledger, run_id="same")
    observations = pd.read_csv(ledger / "candidate_observations.csv")
    assert len(observations) == 1
    assert report["recorded_discovery_run_count"] == 1


def test_reconcile_flags_malformed_and_duplicate_rows(tmp_path):
    source = tmp_path / "discovery.csv"
    _write(source, [
        {"symbol": "AAA", "yahoo_ticker": "AAA.NS"},
        {"symbol": "AAA2", "yahoo_ticker": "AAA.NS"},
        {"symbol": "BO", "yahoo_ticker": "AAA.BO"},
        {"symbol": "EMPTY", "yahoo_ticker": ""},
    ])
    _, report = reconcile_discovery_run(source, tmp_path / "ledger", run_id="r1")
    assert report["valid_unique_candidates"] == 1
    assert report["duplicate_ticker_rows"] == 1
    assert report["malformed_or_non_ns_rows"] == 2


def test_reconcile_records_screener_truncation_diagnostics(tmp_path):
    source = tmp_path / "discovery.csv"
    _write(source, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    _, report = reconcile_discovery_run(
        source, tmp_path / "ledger", run_id="r1",
        summary={"reported_total": 500, "raw_quote_count": 250, "page_limit_reached": True},
    )
    assert report["page_limit_reached"] is True
    assert report["reported_total_exceeds_raw_quote_count"] is True
