"""Conservative, explicitly approved promotion from Yahoo candidates to active research universe."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from nse_equity_research.common.universe_registry import (
    enrich_alias_flags,
)

REVIEW_COLUMNS = [
    "yahoo_ticker",
    "issuer_identity_review",
    "sector_industry_review",
    "alias_review",
    "listing_scope_acknowledgement",
    "reviewer",
    "reviewed_at_ist",
    "notes",
]
ACTIVE_COLUMNS = [
    "symbol", "company_name", "yahoo_ticker", "exchange", "verification_status",
    "sector", "industry", "sector_model", "promoted_at_utc", "approved_by",
    "approval_notes",
]


def _clean(value: Any) -> str:
    return str(value if value is not None else "").strip()


def _number(value: Any) -> float | None:
    try:
        result = float(value)
        if pd.isna(result):
            return None
        return result
    except (TypeError, ValueError):
        return None


def build_promotion_review(
    registry: pd.DataFrame,
    history_coverage: pd.DataFrame | None,
    sector_mapping: dict,
    manual_reviews: pd.DataFrame | None = None,
    *,
    minimum_history_rows: int = 200,
    stale_after_days: int = 7,
) -> pd.DataFrame:
    """Return an auditable gate report; no candidate is promoted by this function."""
    frame = enrich_alias_flags(registry.copy())
    if frame.empty:
        return pd.DataFrame(columns=[
            "yahoo_ticker", "company_name", "eligible", "failed_gates", "passed_gates",
        ])

    history = history_coverage.copy() if history_coverage is not None else pd.DataFrame()
    if not history.empty and "yahoo_ticker" in history:
        history = history.drop_duplicates("yahoo_ticker", keep="last")
        wanted = [c for c in [
            "yahoo_ticker", "coverage_status", "rows", "age_of_latest_bar_days",
            "duplicate_trade_dates", "missing_ohlc_rows", "invalid_ohlc_rows",
            "first_trade_date", "last_trade_date",
        ] if c in history.columns]
        frame = frame.merge(history[wanted], on="yahoo_ticker", how="left", suffixes=("", "_history"))
    else:
        for column in ["coverage_status", "rows", "age_of_latest_bar_days", "duplicate_trade_dates",
                       "missing_ohlc_rows", "invalid_ohlc_rows", "first_trade_date", "last_trade_date"]:
            frame[column] = None

    reviews = manual_reviews.copy() if manual_reviews is not None else pd.DataFrame(columns=REVIEW_COLUMNS)
    for column in REVIEW_COLUMNS:
        if column not in reviews:
            reviews[column] = ""
    if not reviews.empty:
        reviews["yahoo_ticker"] = reviews["yahoo_ticker"].astype(str).str.upper().str.strip()
        reviews = reviews.drop_duplicates("yahoo_ticker", keep="last")
        frame = frame.merge(reviews[REVIEW_COLUMNS], on="yahoo_ticker", how="left")
    else:
        for column in REVIEW_COLUMNS:
            if column != "yahoo_ticker":
                frame[column] = ""

    # Recompute sector model from the metadata currently recorded by Yahoo.
    models = sector_mapping.get("models") or {}
    def sector_model(row: pd.Series) -> str:
        text = f"{_clean(row.get('sector'))} {_clean(row.get('industry'))}".casefold()
        for model, keywords in models.items():
            if any(str(keyword).casefold() in text for keyword in keywords):
                return str(model)
        return "unclassified"

    frame["sector_model"] = frame.apply(sector_model, axis=1)
    rows: list[dict] = []
    for _, row in frame.iterrows():
        passed: list[str] = []
        failed: list[str] = []

        def gate(
            name: str, condition: bool,
            passed_items: list[str] = passed, failed_items: list[str] = failed,
        ) -> None:
            (passed_items if condition else failed_items).append(name)

        gate("Yahoo equity verification", _clean(row.get("last_verification_status")) == "yahoo_equity_verified")
        gate("Yahoo company-name metadata present", bool(_clean(row.get("yahoo_company_name"))))
        gate("Yahoo quote type is EQUITY", _clean(row.get("yahoo_quote_type")).upper() == "EQUITY")
        gate("Yahoo currency is INR", _clean(row.get("yahoo_currency")).upper() == "INR")
        exchange = _clean(row.get("yahoo_exchange")).upper()
        gate("Yahoo exchange metadata is Indian NSE/NSI", exchange in {"NSE", "NSI"} or "NATIONAL STOCK EXCHANGE" in exchange)
        gate("Pre-promotion Yahoo history capture succeeded", _clean(row.get("prepromotion_history_status")) == "success")
        gate("Historical coverage quality passed", _clean(row.get("coverage_status")) == "history_available_quality_checks_passed")
        history_rows = _number(row.get("rows"))
        gate("Minimum historical observations met", history_rows is not None and history_rows >= minimum_history_rows)
        latest_age = _number(row.get("age_of_latest_bar_days"))
        gate("Latest observation is not stale", latest_age is not None and 0 <= latest_age <= stale_after_days)
        for column, label in [
            ("duplicate_trade_dates", "No duplicate trading dates"),
            ("missing_ohlc_rows", "No missing OHLC rows"),
            ("invalid_ohlc_rows", "No invalid OHLC rows"),
        ]:
            number = _number(row.get(column))
            gate(label, number is not None and number == 0)
        gate("Sector metadata present", bool(_clean(row.get("sector"))))
        gate("Industry metadata present", bool(_clean(row.get("industry"))))
        gate("Sector maps to a configured model", _clean(row.get("sector_model")) not in {"", "unclassified"})
        gate("Issuer identity manually reviewed", _clean(row.get("issuer_identity_review")).casefold() == "approved")
        gate("Sector/industry manually reviewed", _clean(row.get("sector_industry_review")).casefold() == "approved")
        gate("Alias/name-change review cleared", _clean(row.get("alias_review")).casefold() == "cleared")
        gate(
            "Yahoo-only listing limitation acknowledged",
            _clean(row.get("listing_scope_acknowledgement")) == "yahoo_only_not_nse_certified",
        )
        gate("Reviewer identified", bool(_clean(row.get("reviewer"))))
        reviewed_at = _clean(row.get("reviewed_at_ist"))
        try:
            parsed_review_date = pd.Timestamp(reviewed_at)
            valid_review_date = bool(reviewed_at) and not pd.isna(parsed_review_date)
        except (TypeError, ValueError):
            valid_review_date = False
        gate("Review date is valid", valid_review_date)
        gate("Manual review notes recorded", bool(_clean(row.get("notes"))))

        rows.append({
            **row.to_dict(),
            "eligible": not failed,
            "passed_gate_count": len(passed),
            "failed_gate_count": len(failed),
            "passed_gates": "; ".join(passed),
            "failed_gates": "; ".join(failed),
            "promotion_decision": "eligible_for_explicit_approval" if not failed else "blocked",
            "coverage_claim": "Yahoo candidate eligibility only; not certification of complete or current NSE listing status",
        })
    return pd.DataFrame(rows)


def prepare_manual_review_template(
    registry: pd.DataFrame,
    existing: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Add blank manual review rows without overwriting previous human decisions."""
    old = existing.copy() if existing is not None else pd.DataFrame(columns=REVIEW_COLUMNS)
    for column in REVIEW_COLUMNS:
        if column not in old:
            old[column] = ""
    old["yahoo_ticker"] = old["yahoo_ticker"].astype(str).str.upper().str.strip()
    known = set(old["yahoo_ticker"])
    additions = []
    for row in registry.to_dict(orient="records"):
        ticker = _clean(row.get("yahoo_ticker")).upper()
        if not ticker or ticker in known:
            continue
        additions.append({
            "yahoo_ticker": ticker,
            "issuer_identity_review": "",
            "sector_industry_review": "",
            "alias_review": "",
            "listing_scope_acknowledgement": "",
            "reviewer": "",
            "reviewed_at_ist": "",
            "notes": "",
        })
    combined = pd.concat([old[REVIEW_COLUMNS], pd.DataFrame(additions, columns=REVIEW_COLUMNS)], ignore_index=True)
    return combined.drop_duplicates("yahoo_ticker", keep="last").sort_values("yahoo_ticker").reset_index(drop=True)


def promote_approved_tickers(
    review_report: pd.DataFrame,
    active_universe: pd.DataFrame | None,
    tickers: list[str],
    *,
    approved_by: str,
    approval_notes: str,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Promote only explicitly selected tickers that passed every gate."""
    selected = [str(t).strip().upper() for t in tickers if str(t).strip()]
    if not selected:
        raise ValueError("At least one ticker must be explicitly selected")
    if len(selected) != len(set(selected)):
        raise ValueError("Duplicate ticker supplied in promotion request")
    if not _clean(approved_by) or not _clean(approval_notes):
        raise ValueError("approved_by and approval_notes are required")
    existing = active_universe.copy() if active_universe is not None else pd.DataFrame(columns=ACTIVE_COLUMNS)
    for column in ACTIVE_COLUMNS:
        if column not in existing:
            existing[column] = ""
    if not existing.empty:
        if not existing["verification_status"].astype(str).str.lower().eq("approved_for_research").all():
            raise ValueError("Existing active universe contains rows without approved_for_research status")
        if not existing["yahoo_ticker"].astype(str).str.upper().str.endswith(".NS").all():
            raise ValueError("Existing active universe contains non-.NS tickers")
        if existing["yahoo_ticker"].astype(str).str.upper().duplicated().any():
            raise ValueError("Existing active universe contains duplicate Yahoo tickers")
    already_active = set(existing["yahoo_ticker"].astype(str).str.upper())
    records = []
    for ticker in selected:
        matches = review_report[review_report["yahoo_ticker"].astype(str).str.upper() == ticker]
        if matches.empty:
            raise ValueError(f"{ticker}: no promotion audit record found")
        row = matches.iloc[-1]
        if not bool(row.get("eligible", False)):
            reasons = _clean(row.get("failed_gates")) or "eligibility gate failed"
            raise ValueError(f"{ticker}: promotion blocked: {reasons}")
        if ticker in already_active:
            raise ValueError(f"{ticker}: already present in active universe")
        records.append({
            "symbol": _clean(row.get("symbol")) or ticker.removesuffix(".NS"),
            "company_name": _clean(row.get("yahoo_company_name")) or _clean(row.get("company_name")),
            "yahoo_ticker": ticker,
            "exchange": "NSE",
            "verification_status": "approved_for_research",
            "sector": _clean(row.get("sector")),
            "industry": _clean(row.get("industry")),
            "sector_model": _clean(row.get("sector_model")),
            "promoted_at_utc": (now or datetime.now(UTC)).astimezone(UTC).isoformat(),
            "approved_by": _clean(approved_by),
            "approval_notes": _clean(approval_notes),
        })
    combined = pd.concat([existing[ACTIVE_COLUMNS], pd.DataFrame(records, columns=ACTIVE_COLUMNS)], ignore_index=True)
    combined["yahoo_ticker"] = combined["yahoo_ticker"].astype(str).str.upper().str.strip()
    if combined["yahoo_ticker"].duplicated().any():
        raise ValueError("Active universe would contain duplicate Yahoo tickers")
    return combined[ACTIVE_COLUMNS].sort_values("yahoo_ticker").reset_index(drop=True)


def load_manual_reviews(path: str | Path) -> pd.DataFrame:
    file = Path(path)
    if not file.exists():
        return pd.DataFrame(columns=REVIEW_COLUMNS)
    frame = pd.read_csv(file, dtype=str).fillna("")
    for column in REVIEW_COLUMNS:
        if column not in frame:
            frame[column] = ""
    return frame[REVIEW_COLUMNS]


def load_history_coverage(path: str | Path | None) -> pd.DataFrame:
    if path is None or not Path(path).exists():
        return pd.DataFrame()
    return pd.read_csv(path)
