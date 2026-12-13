from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from nse_equity_research.common.universe_registry import (
    REGISTRY_COLUMNS,
    build_universe_readiness_report,
    build_verification_queue,
    enrich_alias_flags,
    load_registry,
    normalize_company_name,
    record_verification,
    save_registry,
)

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def _candidate(ticker="ABC.NS", name="ABC Limited", sector="Technology", industry="Software"):
    return {"symbol": ticker[:-3], "company_name": name, "yahoo_ticker": ticker,
            "sector": sector, "industry": industry}


def _result(status="yahoo_equity_verified", name="ABC Limited", sector="Technology"):
    return {"yahoo_ticker": "ABC.NS", "verification_status": status,
            "history_status": "available", "metadata_status": "available",
            "company_name_yahoo": name, "sector": sector, "industry": "Software",
            "verification_message": "test"}


def test_queue_prioritises_never_checked_and_respects_batch_limit():
    candidates = pd.DataFrame([_candidate(f"T{i}.NS") for i in range(5)])
    queue = build_verification_queue(candidates, pd.DataFrame(columns=REGISTRY_COLUMNS), now=NOW, batch_size=3)
    assert queue["yahoo_ticker"].tolist() == ["T0.NS", "T1.NS", "T2.NS"]


def test_queue_skips_verified_ticker_until_refresh_due():
    candidates = pd.DataFrame([_candidate()])
    registry = pd.DataFrame(columns=REGISTRY_COLUMNS)
    registry = record_verification(registry, _candidate(), _result(), now=NOW)
    from nse_equity_research.common.universe_registry import record_candidate_history
    registry = record_candidate_history(
        registry, "ABC.NS", {"status": "success", "rows_written": 250}, now=NOW,
    )
    before_due = build_verification_queue(candidates, registry, now=NOW + timedelta(days=29), history_refresh_days=30)
    at_due = build_verification_queue(candidates, registry, now=NOW + timedelta(days=30), history_refresh_days=30)
    assert before_due.empty
    assert at_due["yahoo_ticker"].tolist() == ["ABC.NS"]


def test_inconclusive_candidate_has_shorter_refresh_interval():
    registry = record_verification(
        pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(),
        _result("history_only_or_metadata_inconclusive"), now=NOW,
    )
    assert build_verification_queue(pd.DataFrame([_candidate()]), registry, now=NOW + timedelta(days=6)).empty
    assert len(build_verification_queue(pd.DataFrame([_candidate()]), registry, now=NOW + timedelta(days=7))) == 1


def test_record_verification_tracks_name_change_and_attempts():
    registry = record_verification(pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), _result(), now=NOW)
    changed = _candidate(name="ABC New Holdings Ltd")
    updated = record_verification(registry, changed, _result(name="ABC New Holdings Ltd"), now=NOW + timedelta(days=30))
    row = updated.iloc[0]
    assert row["attempt_count"] == "2"
    assert row["name_change_flag"] == "possible_company_name_change_review"


def test_alias_flags_are_heuristic_and_do_not_remove_rows():
    registry = pd.DataFrame([
        {"yahoo_ticker": "ABC.NS", "company_name": "Example Industries Limited", "company_name_key": normalize_company_name("Example Industries Limited")},
        {"yahoo_ticker": "EXAMPLE.NS", "company_name": "Example Industries Ltd", "company_name_key": normalize_company_name("Example Industries Ltd")},
    ])
    flagged = enrich_alias_flags(registry)
    assert len(flagged) == 2
    assert flagged["possible_alias_group"].str.startswith("name_match_review:").all()


def test_readiness_report_counts_metadata_sector_models_and_history():
    registry = pd.DataFrame([
        {"yahoo_ticker": "ABC.NS", "company_name": "ABC Ltd", "sector": "Technology", "industry": "IT Services",
         "last_verification_status": "yahoo_equity_verified", "company_name_key": "abc", "name_change_flag": ""},
        {"yahoo_ticker": "XYZ.NS", "company_name": "XYZ Ltd", "sector": "", "industry": "",
         "last_verification_status": "unverified", "company_name_key": "xyz", "name_change_flag": ""},
    ])
    history = pd.DataFrame([{"yahoo_ticker": "ABC.NS", "coverage_status": "history_available_quality_checks_passed", "rows": 250}])
    mapping = {"models": {"it_services": ["it services"]}}
    report, summary = build_universe_readiness_report(registry, sector_mapping=mapping, history_coverage=history)
    assert summary["verified_count"] == 1
    assert summary["sector_known_count"] == 1
    assert summary["sector_model_counts"]["it_services"] == 1
    assert summary["history_coverage_counts"]["not_audited"] == 1
    assert report.loc[report["yahoo_ticker"] == "ABC.NS", "history_coverage_status"].iloc[0] == "history_available_quality_checks_passed"


def test_registry_round_trip_is_atomic_and_deduplicated(tmp_path: Path):
    registry = record_verification(pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), _result(), now=NOW)
    path = tmp_path / "registry.csv"
    save_registry(registry, path)
    loaded = load_registry(path)
    assert len(loaded) == 1
    assert loaded.iloc[0]["yahoo_ticker"] == "ABC.NS"
    assert set(REGISTRY_COLUMNS).issubset(loaded.columns)


def test_provider_error_uses_short_retry_interval():
    result = _result("unverified")
    result["history_status"] = "error"
    registry = record_verification(
        pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), result, now=NOW,
    )
    assert build_verification_queue(pd.DataFrame([_candidate()]), registry, now=NOW + timedelta(days=1)).empty is False


def test_readiness_does_not_claim_delisted_from_missing_yahoo_data():
    registry = pd.DataFrame([{
        "yahoo_ticker": "MISSING.NS", "company_name": "Missing Ltd", "sector": "", "industry": "",
        "last_verification_status": "unverified", "last_history_status": "empty",
        "company_name_key": "missing", "name_change_flag": "",
    }])
    report, summary = build_universe_readiness_report(registry)
    assert report.iloc[0]["universe_readiness_status"] == "provider_data_unavailable_or_symbol_unsupported_not_confirmed"
    assert "delisted" in " ".join(summary["warnings"]).lower()


def test_candidate_history_capture_is_tracked_and_refreshed_separately():
    from nse_equity_research.common.universe_registry import record_candidate_history

    registry = record_verification(
        pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), _result(), now=NOW,
    )
    registry = record_candidate_history(
        registry, "ABC.NS", {"status": "success", "rows_written": 260}, now=NOW,
    )
    candidates = pd.DataFrame([_candidate()])
    assert build_verification_queue(
        candidates, registry, now=NOW + timedelta(days=6), history_refresh_days=7,
    ).empty
    assert len(build_verification_queue(
        candidates, registry, now=NOW + timedelta(days=7), history_refresh_days=7,
    )) == 1


def test_failed_candidate_history_capture_retries_without_waiting_for_identity_refresh():
    from nse_equity_research.common.universe_registry import record_candidate_history

    registry = record_verification(
        pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), _result(), now=NOW,
    )
    registry = record_candidate_history(
        registry, "ABC.NS", {"status": "error", "rows_written": 0, "error": "temporary"}, now=NOW,
    )
    queue = build_verification_queue(
        pd.DataFrame([_candidate()]), registry, now=NOW + timedelta(days=1),
    )
    assert queue["yahoo_ticker"].tolist() == ["ABC.NS"]


def test_identity_refresh_preserves_successful_candidate_history_capture():
    from nse_equity_research.common.universe_registry import record_candidate_history

    registry = record_verification(
        pd.DataFrame(columns=REGISTRY_COLUMNS), _candidate(), _result(), now=NOW,
    )
    registry = record_candidate_history(
        registry, "ABC.NS", {"status": "success", "rows_written": 260}, now=NOW,
    )
    refreshed = record_verification(
        registry, _candidate(), _result(), now=NOW + timedelta(days=30),
    )
    assert refreshed.iloc[0]["prepromotion_history_status"] == "success"
    assert refreshed.iloc[0]["prepromotion_history_rows"] == "260"
