from datetime import UTC, datetime

import pandas as pd
import pytest

from nse_equity_research.common.universe import load_active_universe
from nse_equity_research.common.universe_promotion import (
    ACTIVE_COLUMNS,
    REVIEW_COLUMNS,
    build_promotion_review,
    prepare_manual_review_template,
    promote_approved_tickers,
)
from nse_equity_research.common.universe_registry import (
    REGISTRY_COLUMNS,
    record_candidate_history,
    record_verification,
)

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def candidate(ticker="ABC.NS", name="ABC Bank Limited"):
    return {"symbol": ticker.removesuffix(".NS"), "company_name": name, "yahoo_ticker": ticker,
            "sector": "Financial Services", "industry": "Banks - Diversified"}


def registry_frame(ticker="ABC.NS", name="ABC Bank Limited"):
    result = {
        "yahoo_ticker": ticker,
        "verification_status": "yahoo_equity_verified",
        "history_status": "available",
        "metadata_status": "available",
        "company_name_yahoo": name,
        "sector": "Financial Services",
        "industry": "Banks - Diversified",
        "quote_type": "EQUITY",
        "currency": "INR",
        "exchange": "NSI",
        "verification_message": "test",
    }
    registry = record_verification(pd.DataFrame(columns=REGISTRY_COLUMNS), candidate(ticker, name), result, now=NOW)
    return record_candidate_history(
        registry, ticker, {"status": "success", "rows_written": 250}, now=NOW,
    )


def history_frame(ticker="ABC.NS"):
    return pd.DataFrame([{
        "yahoo_ticker": ticker,
        "coverage_status": "history_available_quality_checks_passed",
        "rows": 250,
        "age_of_latest_bar_days": 1,
        "duplicate_trade_dates": 0,
        "missing_ohlc_rows": 0,
        "invalid_ohlc_rows": 0,
        "first_trade_date": "2025-12-01",
        "last_trade_date": "2026-12-08",
    }])


def manual_frame(ticker="ABC.NS"):
    return pd.DataFrame([{
        "yahoo_ticker": ticker,
        "issuer_identity_review": "approved",
        "sector_industry_review": "approved",
        "alias_review": "cleared",
        "listing_scope_acknowledgement": "yahoo_only_not_nse_certified",
        "reviewer": "Reviewer A",
        "reviewed_at_ist": "2026-12-09T17:30:00+05:30",
        "notes": "Reviewed against the project's available issuer metadata.",
    }])


def test_all_gates_pass_but_candidate_is_only_eligible_not_auto_promoted():
    report = build_promotion_review(
        registry_frame(), history_frame(), {"models": {"bank": ["bank"]}}, manual_frame(),
    )
    assert bool(report.iloc[0]["eligible"])
    assert report.iloc[0]["promotion_decision"] == "eligible_for_explicit_approval"


def test_missing_metadata_blocks_promotion():
    registry = registry_frame()
    registry.loc[0, "yahoo_currency"] = ""
    report = build_promotion_review(
        registry, history_frame(), {"models": {"bank": ["bank"]}}, manual_frame(),
    )
    assert not bool(report.iloc[0]["eligible"])
    assert "Yahoo currency is INR" in report.iloc[0]["failed_gates"]


def test_insufficient_or_stale_history_blocks_promotion():
    history = history_frame()
    history.loc[0, "rows"] = 199
    history.loc[0, "age_of_latest_bar_days"] = 8
    report = build_promotion_review(
        registry_frame(), history, {"models": {"bank": ["bank"]}}, manual_frame(),
    )
    assert not bool(report.iloc[0]["eligible"])
    assert "Minimum historical observations met" in report.iloc[0]["failed_gates"]
    assert "Latest observation is not stale" in report.iloc[0]["failed_gates"]


def test_data_quality_or_sector_model_failure_blocks_promotion():
    history = history_frame()
    history.loc[0, "duplicate_trade_dates"] = 1
    report = build_promotion_review(
        registry_frame(), history, {"models": {"insurance": ["insurance"]}}, manual_frame(),
    )
    assert not bool(report.iloc[0]["eligible"])
    assert "No duplicate trading dates" in report.iloc[0]["failed_gates"]
    assert "Sector maps to a configured model" in report.iloc[0]["failed_gates"]


def test_manual_review_is_mandatory():
    report = build_promotion_review(
        registry_frame(), history_frame(), {"models": {"bank": ["bank"]}},
        pd.DataFrame(columns=REVIEW_COLUMNS),
    )
    assert not bool(report.iloc[0]["eligible"])
    assert "Issuer identity manually reviewed" in report.iloc[0]["failed_gates"]
    assert "Yahoo-only listing limitation acknowledged" in report.iloc[0]["failed_gates"]


def test_manual_review_template_preserves_decisions_and_adds_new_tickers():
    registry = pd.concat([registry_frame("ABC.NS"), registry_frame("XYZ.NS", "XYZ Bank Ltd")], ignore_index=True)
    existing = manual_frame("ABC.NS")
    result = prepare_manual_review_template(registry, existing)
    assert len(result) == 2
    assert result.loc[result["yahoo_ticker"] == "ABC.NS", "issuer_identity_review"].iloc[0] == "approved"
    assert result.loc[result["yahoo_ticker"] == "XYZ.NS", "issuer_identity_review"].iloc[0] == ""


def test_explicit_promotion_requires_eligible_ticker_and_operator():
    report = build_promotion_review(
        registry_frame(), history_frame(), {"models": {"bank": ["bank"]}}, manual_frame(),
    )
    active = promote_approved_tickers(
        report, pd.DataFrame(columns=ACTIVE_COLUMNS), ["ABC.NS"],
        approved_by="Operator A", approval_notes="Explicitly approved after review.", now=NOW,
    )
    assert active.iloc[0]["verification_status"] == "approved_for_research"
    assert active.iloc[0]["approved_by"] == "Operator A"


def test_blocked_ticker_cannot_be_promoted():
    report = build_promotion_review(
        registry_frame(), history_frame(), {"models": {"bank": ["bank"]}},
        pd.DataFrame(columns=REVIEW_COLUMNS),
    )
    with pytest.raises(ValueError, match="promotion blocked"):
        promote_approved_tickers(
            report, pd.DataFrame(columns=ACTIVE_COLUMNS), ["ABC.NS"],
            approved_by="Operator A", approval_notes="Try promotion",
        )


def test_active_loader_rejects_empty_active_universe(tmp_path):
    path = tmp_path / "active.csv"
    pd.DataFrame(columns=ACTIVE_COLUMNS).to_csv(path, index=False)
    with pytest.raises(ValueError, match="Active research universe is empty"):
        load_active_universe(path)


def test_active_loader_accepts_only_explicitly_promoted_rows(tmp_path):
    path = tmp_path / "active.csv"
    row = {
        "symbol": "ABC", "company_name": "ABC Bank Limited", "yahoo_ticker": "ABC.NS",
        "exchange": "NSE", "verification_status": "approved_for_research",
        "sector": "Financial Services", "industry": "Banks", "sector_model": "bank",
        "promoted_at_utc": NOW.isoformat(), "approved_by": "Operator A", "approval_notes": "Approved",
    }
    pd.DataFrame([row]).to_csv(path, index=False)
    active = load_active_universe(path)
    assert active["yahoo_ticker"].tolist() == ["ABC.NS"]


def test_active_loader_rejects_duplicate_symbols(tmp_path):
    path = tmp_path / "active.csv"
    row = {
        "symbol": "ABC", "company_name": "ABC Bank Limited", "yahoo_ticker": "ABC.NS",
        "exchange": "NSE", "verification_status": "approved_for_research",
        "sector": "Financial Services", "industry": "Banks", "sector_model": "bank",
        "promoted_at_utc": NOW.isoformat(), "approved_by": "Operator A", "approval_notes": "Approved",
    }
    pd.DataFrame([row, row]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="duplicate Yahoo tickers"):
        load_active_universe(path)
