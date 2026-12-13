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


def test_same_run_replay_returns_identical_report_and_does_not_rewrite_history(tmp_path):
    source = tmp_path / "discovery.csv"
    _write(source, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    ledger = tmp_path / "ledger"
    first_registry, first_report = reconcile_discovery_run(source, ledger, run_id="stable")
    observations_path = ledger / "candidate_observations.csv"
    before = observations_path.read_bytes()
    replay_registry, replay_report = reconcile_discovery_run(source, ledger, run_id="stable")
    assert replay_report == first_report
    pd.testing.assert_frame_equal(first_registry, replay_registry)
    assert observations_path.read_bytes() == before


def test_same_run_id_rejects_different_input(tmp_path):
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    _write(first, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    _write(second, [{"symbol": "BBB", "yahoo_ticker": "BBB.NS"}])
    ledger = tmp_path / "ledger"
    reconcile_discovery_run(first, ledger, run_id="collision")
    import pytest
    with pytest.raises(ValueError, match="different input or summary"):
        reconcile_discovery_run(second, ledger, run_id="collision")


def test_incomplete_run_does_not_increase_absence_streak(tmp_path):
    first = tmp_path / "first.csv"
    incomplete = tmp_path / "incomplete.csv"
    third = tmp_path / "third.csv"
    _write(first, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    _write(incomplete, [{"symbol": "BBB", "yahoo_ticker": "BBB.NS"}])
    _write(third, [{"symbol": "CCC", "yahoo_ticker": "CCC.NS"}])
    ledger = tmp_path / "ledger"
    reconcile_discovery_run(first, ledger, run_id="complete-1")
    reconcile_discovery_run(incomplete, ledger, run_id="limited", summary={"page_limit_reached": True})
    registry, _ = reconcile_discovery_run(third, ledger, run_id="complete-2")
    by_ticker = registry.set_index("yahoo_ticker")
    assert int(by_ticker.loc["AAA.NS", "consecutive_runs_absent"]) == 1


def test_naive_observed_at_is_rejected(tmp_path):
    import pytest
    source = tmp_path / "discovery.csv"
    _write(source, [{"symbol": "AAA", "yahoo_ticker": "AAA.NS"}])
    with pytest.raises(ValueError, match="timezone-aware"):
        reconcile_discovery_run(source, tmp_path / "ledger", run_id="naive", observed_at=datetime(2026, 12, 1))
