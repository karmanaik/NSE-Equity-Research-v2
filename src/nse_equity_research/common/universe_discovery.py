"""Yahoo Finance India equity candidate discovery and local universe quality audits.

Discovery is deliberately candidate generation, not an exchange-certified security master.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path

import pandas as pd

DISCOVERY_COLUMNS = [
    "symbol", "company_name", "yahoo_ticker", "exchange", "verification_status",
    "notes", "candidate_source", "discovered_at_utc", "yahoo_exchange", "quote_type",
    "currency", "sector", "industry", "market_cap",
]


def _yahoo_screener(query: object, offset: int, size: int) -> dict:
    import yfinance as yf

    return yf.screen(query, offset=offset, size=size, sortField="ticker", sortAsc=True)


def discover_yahoo_nse_candidates(
    screen_fn: Callable[..., dict] | None = None,
    *,
    max_pages: int = 2,
    page_size: int = 250,
    pause_seconds: float = 1.0,
    sleeper: Callable[[float], None] = time.sleep,
    discovered_at: datetime | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Discover a bounded Yahoo India equity screener subset.

    The query is region=IN and quoteType=EQUITY. Only Yahoo symbols ending in
    .NS are retained. Yahoo screener results are dynamic and capped/paginated;
    this function never claims that the returned list is all NSE listings.
    """
    if not 1 <= int(max_pages) <= 8:
        raise ValueError("max_pages must be between 1 and 8")
    if not 1 <= int(page_size) <= 250:
        raise ValueError("page_size must be between 1 and 250")
    if pause_seconds < 0 or pause_seconds > 10:
        raise ValueError("pause_seconds must be between 0 and 10")

    if screen_fn is None:
        from yfinance import EquityQuery

        query: object = EquityQuery("eq", ["region", "in"])
        screen_fn = _yahoo_screener
    else:
        # Tests and controlled callers can inject a screen function. The query
        # marker remains explicit without requiring yfinance to be installed.
        query = {"region": "in", "quoteType": "EQUITY"}

    timestamp = (discovered_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    collected: list[dict] = []
    page_stats: list[dict] = []
    raw_count = 0
    total_reported: int | None = None

    for page in range(int(max_pages)):
        offset = page * int(page_size)
        response = screen_fn(query, offset=offset, size=int(page_size)) or {}
        quotes = response.get("quotes") or []
        if not isinstance(quotes, list):
            raise TypeError("Yahoo screener response 'quotes' must be a list")
        raw_count += len(quotes)
        if response.get("total") is not None:
            try:
                total_reported = int(response["total"])
            except (TypeError, ValueError):
                total_reported = None
        page_stats.append({"page": page + 1, "offset": offset, "received": len(quotes)})

        for quote in quotes:
            if not isinstance(quote, dict):
                continue
            ticker = str(quote.get("symbol") or "").strip().upper()
            quote_type = str(quote.get("quoteType") or "").strip().upper()
            if not ticker.endswith(".NS") or quote_type != "EQUITY":
                continue
            company = str(quote.get("longName") or quote.get("shortName") or "").strip()
            symbol = ticker[:-3]
            collected.append({
                "symbol": symbol,
                "company_name": company,
                "yahoo_ticker": ticker,
                "exchange": "NSE",
                "verification_status": "candidate_discovered_yahoo_screener",
                "notes": "Yahoo India equity screener candidate; verify history and metadata before ingestion.",
                "candidate_source": "Yahoo Finance India equity screener",
                "discovered_at_utc": timestamp,
                "yahoo_exchange": str(quote.get("exchange") or ""),
                "quote_type": quote_type,
                "currency": str(quote.get("currency") or ""),
                "sector": str(quote.get("sector") or ""),
                "industry": str(quote.get("industry") or ""),
                "market_cap": quote.get("marketCap"),
            })
        if not quotes or len(quotes) < int(page_size):
            break
        if page + 1 < int(max_pages) and pause_seconds:
            sleeper(pause_seconds)

    frame = pd.DataFrame(collected, columns=DISCOVERY_COLUMNS)
    if not frame.empty:
        frame = frame.drop_duplicates("yahoo_ticker", keep="first")
        frame = frame.sort_values("yahoo_ticker").reset_index(drop=True)
    page_limit_reached = bool(
        len(page_stats) == int(max_pages)
        and page_stats
        and page_stats[-1]["received"] == int(page_size)
    )
    reported_total_exceeds_raw = (
        total_reported > raw_count if total_reported is not None else None
    )
    summary = {
        "provider": "Yahoo Finance via yfinance screener",
        "query_region": "IN",
        "query_quote_type": "EQUITY",
        "pages_requested": len(page_stats),
        "max_pages_requested": int(max_pages),
        "page_size": int(page_size),
        "page_limit_reached": page_limit_reached,
        "reported_total_exceeds_raw_quote_count": reported_total_exceeds_raw,
        "page_results": page_stats,
        "raw_quote_count": raw_count,
        "nse_suffix_equity_candidates": len(frame),
        "unique_candidate_count": int(frame["yahoo_ticker"].nunique()) if not frame.empty else 0,
        "reported_total": total_reported,
        "discovery_timestamp_utc": timestamp,
        "coverage_claim": "yahoo_screener_subset_not_complete_nse_universe",
        "limitations": [
            "Yahoo's India equity screener is dynamic and result-limited.",
            "Only .NS equity results are retained; BSE-only listings and other instruments are excluded.",
            "Screener presence does not prove current NSE listing status or correct issuer mapping.",
            "Candidates require separate price-history and metadata verification before ingestion.",
        ],
    }
    return frame, summary


def merge_candidate_file(candidate_path: str | Path, discovered: pd.DataFrame) -> dict:
    """Append newly discovered symbols to the candidate file without replacing manual rows."""
    path = Path(candidate_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = pd.read_csv(path, dtype=str).fillna("")
    else:
        existing = pd.DataFrame(columns=DISCOVERY_COLUMNS)
    for column in DISCOVERY_COLUMNS:
        if column not in existing:
            existing[column] = ""
    incoming = discovered.copy()
    for column in DISCOVERY_COLUMNS:
        if column not in incoming:
            incoming[column] = ""
    before = set(existing["yahoo_ticker"].astype(str).str.upper())
    incoming = incoming[~incoming["yahoo_ticker"].astype(str).str.upper().isin(before)]
    combined = pd.concat([existing[DISCOVERY_COLUMNS], incoming[DISCOVERY_COLUMNS]], ignore_index=True)
    combined["yahoo_ticker"] = combined["yahoo_ticker"].astype(str).str.upper().str.strip()
    combined = combined[combined["yahoo_ticker"] != ""].drop_duplicates("yahoo_ticker", keep="first")
    combined.to_csv(path, index=False)
    return {
        "candidate_file": str(path),
        "previous_candidate_count": len(before - {""}),
        "new_candidates_added": len(incoming),
        "candidate_count_after_merge": len(combined),
    }


def audit_historical_coverage(
    candidates: pd.DataFrame,
    historical_dir: str | Path,
    *,
    as_of: date | None = None,
    min_rows: int = 200,
    stale_after_days: int = 7,
) -> tuple[pd.DataFrame, dict]:
    """Measure local Parquet history availability without inventing an exchange calendar."""
    root = Path(historical_dir)
    today = as_of or date.today()
    rows: list[dict] = []
    for candidate in candidates.to_dict(orient="records"):
        ticker = str(candidate.get("yahoo_ticker") or "").strip().upper()
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker)
        path = root / f"{safe}.parquet"
        row = {
            "symbol": candidate.get("symbol", ""),
            "company_name": candidate.get("company_name", ""),
            "yahoo_ticker": ticker,
            "sector": candidate.get("sector", ""),
            "industry": candidate.get("industry", ""),
            "history_file_exists": path.exists(),
            "rows": 0,
            "first_trade_date": None,
            "last_trade_date": None,
            "age_of_latest_bar_days": None,
            "duplicate_trade_dates": 0,
            "missing_ohlc_rows": None,
            "invalid_ohlc_rows": None,
            "max_observed_gap_calendar_days": None,
            "coverage_status": "no_history",
            "coverage_note": "No local Parquet history found.",
        }
        if path.exists():
            try:
                data = pd.read_parquet(path)
                row["rows"] = len(data)
                if "trade_date" not in data.columns:
                    raise ValueError("trade_date column missing")
                dates = pd.to_datetime(data["trade_date"], errors="coerce").dropna().dt.date
                row["duplicate_trade_dates"] = int(dates.duplicated().sum())
                if not dates.empty:
                    ordered = sorted(set(dates))
                    first, last = ordered[0], ordered[-1]
                    age = (today - last).days
                    row["first_trade_date"] = first.isoformat()
                    row["last_trade_date"] = last.isoformat()
                    row["age_of_latest_bar_days"] = age
                    row["max_observed_gap_calendar_days"] = max(
                        ((right - left).days for left, right in pairwise(ordered)),
                        default=0,
                    )
                ohlc = [column for column in ["Open", "High", "Low", "Close"] if column in data]
                if len(ohlc) == 4:
                    numeric = data[ohlc].apply(pd.to_numeric, errors="coerce")
                    row["missing_ohlc_rows"] = int(numeric.isna().any(axis=1).sum())
                    invalid = (
                        (numeric["High"] < numeric[["Open", "Close", "Low"]].max(axis=1))
                        | (numeric["Low"] > numeric[["Open", "Close", "High"]].min(axis=1))
                    )
                    row["invalid_ohlc_rows"] = int(invalid.fillna(False).sum())
                else:
                    row["missing_ohlc_rows"] = len(data)
                    row["invalid_ohlc_rows"] = None

                if dates.empty:
                    row["coverage_status"] = "invalid_history"
                    row["coverage_note"] = "No parseable trade_date values."
                elif age > stale_after_days:
                    row["coverage_status"] = "stale_history"
                    row["coverage_note"] = f"Latest bar is {age} calendar days old."
                elif len(data) < min_rows:
                    row["coverage_status"] = "sparse_history"
                    row["coverage_note"] = f"Only {len(data)} rows; configured minimum is {min_rows}."
                elif row["duplicate_trade_dates"] or (row["missing_ohlc_rows"] or 0) or (row["invalid_ohlc_rows"] or 0):
                    row["coverage_status"] = "history_needs_quality_review"
                    row["coverage_note"] = "History exists but contains duplicate dates or OHLC quality issues."
                else:
                    row["coverage_status"] = "history_available_quality_checks_passed"
                    row["coverage_note"] = "Basic local history checks passed; session-calendar completeness is not assessed."
            except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
                row["coverage_status"] = "history_read_error"
                row["coverage_note"] = str(exc)[:300]
        rows.append(row)

    report = pd.DataFrame(rows)
    counts = report["coverage_status"].value_counts().to_dict() if not report.empty else {}
    summary = {
        "candidate_count": len(report),
        "coverage_status_counts": {str(key): int(value) for key, value in counts.items()},
        "history_available_count": int((report["coverage_status"] == "history_available_quality_checks_passed").sum()) if not report.empty else 0,
        "sector_known_count": int(report["sector"].astype(str).str.strip().ne("").sum()) if not report.empty else 0,
        "industry_known_count": int(report["industry"].astype(str).str.strip().ne("").sum()) if not report.empty else 0,
        "calendar_completeness_assessed": False,
        "coverage_claim": "local_history_coverage_for_supplied_candidates_only",
        "warning": "Observed date gaps are not compared with an exchange holiday calendar; this is not a complete-session coverage percentage.",
    }
    return report, summary
