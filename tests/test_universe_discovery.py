from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from nse_equity_research.common.universe_discovery import (
    audit_historical_coverage,
    discover_yahoo_nse_candidates,
    merge_candidate_file,
)


def _quote(symbol, quote_type="EQUITY", **extra):
    return {
        "symbol": symbol,
        "quoteType": quote_type,
        "longName": f"{symbol} Company",
        "exchange": "NSI",
        "currency": "INR",
        "sector": "Technology",
        "industry": "Software",
        "marketCap": 123456,
        **extra,
    }


def test_discovery_filters_to_nse_suffix_equities_and_deduplicates():
    pages = {
        0: {"total": 4, "quotes": [
            _quote("ABC.NS"), _quote("ABC.BO"), _quote("FUND.NS", "ETF"),
            _quote("XYZ.NS"),
        ]},
    }
    frame, summary = discover_yahoo_nse_candidates(
        screen_fn=lambda query, offset, size: pages[offset],
        max_pages=1,
        page_size=10,
        pause_seconds=0,
    )
    assert frame["yahoo_ticker"].tolist() == ["ABC.NS", "XYZ.NS"]
    assert summary["raw_quote_count"] == 4
    assert summary["coverage_claim"] == "yahoo_screener_subset_not_complete_nse_universe"
    assert frame.iloc[0]["sector"] == "Technology"


def test_discovery_paginates_with_bounded_offsets():
    calls = []

    def fake_screen(query, offset, size):
        calls.append((offset, size))
        if offset == 0:
            return {"quotes": [_quote(f"A{i}.NS") for i in range(size)], "total": 260}
        return {"quotes": [_quote("LAST.NS")], "total": 260}

    frame, summary = discover_yahoo_nse_candidates(
        screen_fn=fake_screen, max_pages=2, page_size=2, pause_seconds=0
    )
    assert calls == [(0, 2), (2, 2)]
    assert len(frame) == 3
    assert summary["pages_requested"] == 2
    assert summary["page_limit_reached"] is False
    assert summary["reported_total_exceeds_raw_quote_count"] is True


def test_discovery_rejects_excessive_page_limits():
    with pytest.raises(ValueError):
        discover_yahoo_nse_candidates(screen_fn=lambda *a, **k: {}, max_pages=9)
    with pytest.raises(ValueError):
        discover_yahoo_nse_candidates(screen_fn=lambda *a, **k: {}, page_size=251)


def test_merge_candidate_file_preserves_manual_rows_and_appends_new(tmp_path: Path):
    path = tmp_path / "candidates.csv"
    pd.DataFrame([{
        "symbol": "MANUAL", "company_name": "Manual Ltd", "yahoo_ticker": "MANUAL.NS",
        "exchange": "NSE", "verification_status": "candidate", "notes": "manual",
    }]).to_csv(path, index=False)
    discovered = pd.DataFrame([{
        "symbol": "NEW", "company_name": "New Ltd", "yahoo_ticker": "NEW.NS",
        "exchange": "NSE", "verification_status": "candidate_discovered_yahoo_screener",
        "notes": "discovered", "candidate_source": "Yahoo Finance India equity screener",
    }])
    result = merge_candidate_file(path, discovered)
    saved = pd.read_csv(path, dtype=str).fillna("")
    assert result["new_candidates_added"] == 1
    assert set(saved["yahoo_ticker"]) == {"MANUAL.NS", "NEW.NS"}
    assert saved.loc[saved["yahoo_ticker"] == "MANUAL.NS", "notes"].iloc[0] == "manual"


def test_historical_coverage_classifies_clean_history(tmp_path: Path, monkeypatch):
    historical = tmp_path / "market"
    historical.mkdir()
    dates = pd.bdate_range(end="2026-12-08", periods=220)
    frame = pd.DataFrame({
        "trade_date": dates,
        "Open": 100.0,
        "High": 102.0,
        "Low": 99.0,
        "Close": 101.0,
        "Volume": 10000,
    })
    # The audit's Parquet reader is isolated here so this unit test does not
    # require the optional runtime Parquet engine to be installed in CI.
    (historical / "ABC.NS.parquet").touch()
    monkeypatch.setattr(pd, "read_parquet", lambda path: frame.copy())
    candidates = pd.DataFrame([{
        "symbol": "ABC", "company_name": "ABC Ltd", "yahoo_ticker": "ABC.NS",
        "sector": "Technology", "industry": "Software",
    }])
    report, summary = audit_historical_coverage(
        candidates, historical, as_of=date(2026, 12, 9)
    )
    assert report.iloc[0]["coverage_status"] == "history_available_quality_checks_passed"
    assert summary["history_available_count"] == 1
    assert summary["calendar_completeness_assessed"] is False


def test_historical_coverage_keeps_missing_history_explicit(tmp_path: Path):
    candidates = pd.DataFrame([{
        "symbol": "MISS", "company_name": "Missing Ltd", "yahoo_ticker": "MISS.NS"
    }])
    report, summary = audit_historical_coverage(candidates, tmp_path)
    assert report.iloc[0]["coverage_status"] == "no_history"
    assert summary["coverage_status_counts"]["no_history"] == 1


def test_discovery_reports_possible_pagination_truncation_at_page_cap():
    def fake_screen(query, offset, size):
        return {"total": 999, "quotes": [_quote(f"A{offset + i}.NS") for i in range(size)]}

    _, summary = discover_yahoo_nse_candidates(
        screen_fn=fake_screen, max_pages=2, page_size=2, pause_seconds=0
    )
    assert summary["page_limit_reached"] is True
    assert summary["reported_total_exceeds_raw_quote_count"] is True
