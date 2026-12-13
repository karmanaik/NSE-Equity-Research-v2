from datetime import UTC, datetime

import pandas as pd
import pytest

from nse_equity_research.common.research_scope import (
    SNAPSHOT_COLUMNS,
    assess_point_in_time_scope,
    audit_identity_crosswalk,
    audit_membership_snapshots,
    capture_current_universe_snapshot,
)


def active_frame():
    return pd.DataFrame([{
        "yahoo_ticker": "ABC.NS", "company_name": "ABC Limited", "sector": "Industrials",
        "industry": "Engineering", "sector_model": "capital_goods",
        "verification_status": "approved_for_research", "approved_by": "reviewer",
        "approval_notes": "Manual review complete",
    }])


def test_capture_snapshot_records_current_approved_subset_only():
    result, metadata = capture_current_universe_snapshot(
        active_frame(), captured_at=datetime(2026, 1, 1, tzinfo=UTC)
    )
    assert list(result.columns) == SNAPSHOT_COLUMNS
    assert result.loc[0, "yahoo_ticker"] == "ABC.NS"
    assert result.loc[0, "snapshot_scope"] == "approved_yahoo_subset_not_complete_nse_master"
    assert result.loc[0, "issuer_identity_key"] == ""
    assert metadata["ticker_count"] == 1


def test_capture_rejects_empty_universe():
    with pytest.raises(ValueError, match="empty active universe"):
        capture_current_universe_snapshot(pd.DataFrame())


def test_capture_rejects_duplicate_tickers():
    frame = pd.concat([active_frame(), active_frame()], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate Yahoo tickers"):
        capture_current_universe_snapshot(frame)


def test_snapshot_audit_detects_duplicate_ticker_within_snapshot():
    snapshots = pd.DataFrame([
        {"snapshot_id": "s1", "snapshot_at_utc": "2026-01-01T00:00:00Z", "yahoo_ticker": "ABC.NS"},
        {"snapshot_id": "s1", "snapshot_at_utc": "2026-01-01T00:00:00Z", "yahoo_ticker": "ABC.NS"},
    ])
    result = audit_membership_snapshots(snapshots)
    assert result["status"] == "INVALID"
    assert "duplicate_ticker_within_snapshot" in result["issues"]


def test_no_snapshots_never_claim_point_in_time_control():
    result = assess_point_in_time_scope("2020-01-01", "2025-12-31", pd.DataFrame())
    assert result["status"] == "NO_HISTORICAL_SNAPSHOTS"
    assert result["point_in_time_controlled"] is False
    assert result["survivorship_bias_controlled"] is False


def test_snapshot_in_period_is_only_an_observation_not_pit_proof():
    snapshots, _ = capture_current_universe_snapshot(
        active_frame(), captured_at=datetime(2024, 6, 1, tzinfo=UTC)
    )
    result = assess_point_in_time_scope("2024-01-01", "2024-12-31", snapshots)
    assert result["status"] == "SNAPSHOT_OBSERVATIONS_ONLY"
    assert result["snapshot_observation_count_in_period"] == 1
    assert result["point_in_time_controlled"] is False
    assert "membership between capture dates" in result["interpretation"]


def test_snapshot_outside_period_means_retrospective_current_universe():
    snapshots, _ = capture_current_universe_snapshot(
        active_frame(), captured_at=datetime(2026, 1, 1, tzinfo=UTC)
    )
    result = assess_point_in_time_scope("2020-01-01", "2024-12-31", snapshots)
    assert result["status"] == "CURRENT_UNIVERSE_RETROSPECTIVE"


def test_identity_crosswalk_is_not_inferred_when_empty():
    result = audit_identity_crosswalk(pd.DataFrame())
    assert result["status"] == "NOT_ESTABLISHED"
    assert result["approved_rows"] == 0


def test_approved_identity_crosswalk_requires_review_provenance():
    result = audit_identity_crosswalk(pd.DataFrame([{
        "yahoo_ticker": "OLD.NS", "issuer_identity_key": "issuer-1",
        "valid_from": "2020-01-01", "valid_to": "2021-01-01",
        "relationship_type": "ticker_change", "review_status": "approved",
        "reviewer": "reviewer", "reviewed_at_utc": "2026-01-01T00:00:00Z",
        "notes": "Reviewed against issuer record",
    }]))
    assert result["status"] == "PRESENT_REQUIRES_MANUAL_VALIDATION"
    assert result["approved_rows"] == 1
    assert result["issues"] == []


def test_invalid_research_period_rejected():
    with pytest.raises(ValueError, match="Invalid research period"):
        assess_point_in_time_scope("2025-01-01", "2024-01-01", pd.DataFrame())


def test_overlapping_approved_ticker_identity_periods_are_flagged():
    rows = []
    for start, end, issuer in [("2020-01-01", "2022-01-01", "issuer-1"),
                              ("2021-06-01", "2023-01-01", "issuer-2")]:
        rows.append({
            "yahoo_ticker": "ABC.NS", "issuer_identity_key": issuer,
            "valid_from": start, "valid_to": end, "relationship_type": "ticker_change",
            "review_status": "approved", "reviewer": "reviewer",
            "reviewed_at_utc": "2026-01-01T00:00:00Z", "notes": "Reviewed",
        })
    result = audit_identity_crosswalk(pd.DataFrame(rows))
    assert result["status"] == "INVALID"
    assert any(issue.startswith("overlapping_approved_validity_periods") for issue in result["issues"])
