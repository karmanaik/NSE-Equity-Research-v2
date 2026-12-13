from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = {
    "symbol", "company_name", "yahoo_ticker", "exchange", "verification_status"
}
CANDIDATE_COLUMNS = [
    "symbol", "company_name", "yahoo_ticker", "exchange", "verification_status", "notes"
]


def load_universe(csv_path: str | Path) -> pd.DataFrame:
    frame = pd.read_csv(csv_path, dtype=str).fillna("")
    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"Universe file is missing required columns: {sorted(missing)}")
    frame["symbol"] = frame["symbol"].str.strip().str.upper()
    frame["yahoo_ticker"] = frame["yahoo_ticker"].str.strip().str.upper()
    frame["exchange"] = frame["exchange"].str.strip().str.upper()
    frame = frame[(frame["yahoo_ticker"] != "") & (frame["exchange"] == "NSE")].copy()
    frame = frame.drop_duplicates(subset=["yahoo_ticker"], keep="last")
    return frame.reset_index(drop=True)


def load_candidate_universe(csv_path: str | Path) -> pd.DataFrame:
    """Load a user-maintained candidate list; this is not an exhaustive discovery source."""
    frame = pd.read_csv(csv_path, dtype=str).fillna("")
    missing = set(CANDIDATE_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"Candidate file is missing required columns: {sorted(missing)}")
    frame["symbol"] = frame["symbol"].str.strip().str.upper()
    frame["yahoo_ticker"] = frame["yahoo_ticker"].str.strip().str.upper()
    frame["exchange"] = frame["exchange"].str.strip().str.upper()
    frame = frame[(frame["yahoo_ticker"] != "") & (frame["exchange"] == "NSE")].copy()
    frame = frame.drop_duplicates(subset=["yahoo_ticker"], keep="last")
    return frame.reset_index(drop=True)


def verify_yahoo_ticker(ticker: str, ticker_factory: Callable | None = None) -> dict:
    """Verify that Yahoo returns price history and equity metadata for a candidate.

    A successful result means Yahoo has usable data and labels the instrument as an
    INR equity on the Indian exchange. It does NOT prove that the security is currently
    listed on NSE or that the candidate universe is complete.
    """
    if ticker_factory is None:
        import yfinance as yf
        ticker_factory = yf.Ticker

    instrument = ticker_factory(ticker)
    result = {
        "yahoo_ticker": ticker,
        "history_status": "not_checked",
        "metadata_status": "not_checked",
        "quote_type": "",
        "currency": "",
        "exchange": "",
        "company_name_yahoo": "",
        "sector": "",
        "industry": "",
        "market_cap": None,
        "verification_status": "unverified",
        "verification_message": "",
    }
    try:
        history = instrument.history(period="3mo", interval="1d", auto_adjust=False)
        if history is not None and not history.empty:
            result["history_status"] = "available"
        else:
            result["history_status"] = "empty"
    except Exception as exc:  # Yahoo/network errors are retained as audit results.  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        result["history_status"] = "error"
        result["verification_message"] = f"History: {str(exc)[:250]}"

    try:
        info = instrument.get_info() or {}
        result["quote_type"] = str(info.get("quoteType") or "").upper()
        result["currency"] = str(info.get("currency") or "").upper()
        result["exchange"] = str(info.get("exchange") or "")
        result["company_name_yahoo"] = str(
            info.get("longName") or info.get("shortName") or ""
        )
        result["sector"] = str(info.get("sector") or "")
        result["industry"] = str(info.get("industry") or "")
        result["market_cap"] = info.get("marketCap")
        result["metadata_status"] = "available" if info else "empty"
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        result["metadata_status"] = "error"
        message = f"Metadata: {str(exc)[:250]}"
        result["verification_message"] = "; ".join(
            part for part in [result["verification_message"], message] if part
        )

    exchange_text = result["exchange"].upper()
    exchange_looks_indian = exchange_text in {"NSI", "NSE"} or "NATIONAL STOCK EXCHANGE" in exchange_text
    if (
        result["history_status"] == "available"
        and result["metadata_status"] == "available"
        and result["quote_type"] == "EQUITY"
        and result["currency"] == "INR"
        and exchange_looks_indian
    ):
        result["verification_status"] = "yahoo_equity_verified"
        result["verification_message"] = "Yahoo history and equity metadata available; exchange/listing not independently certified."
    elif result["history_status"] == "available":
        result["verification_status"] = "history_only_or_metadata_inconclusive"
        if not result["verification_message"]:
            result["verification_message"] = "Price history exists, but equity/exchange metadata did not meet verification rules."
    else:
        result["verification_status"] = "unverified"
        if not result["verification_message"]:
            result["verification_message"] = "No usable Yahoo price history."
    return result


def build_universe_audit(
    candidates: pd.DataFrame,
    verifier: Callable[[str], dict] = verify_yahoo_ticker,
) -> pd.DataFrame:
    rows = []
    for candidate in candidates.to_dict(orient="records"):
        check = verifier(candidate["yahoo_ticker"])
        rows.append({**candidate, **check})
    return pd.DataFrame(rows)


def universe_coverage_summary(audit: pd.DataFrame) -> dict:
    total = len(audit)
    verified = int((audit["verification_status"] == "yahoo_equity_verified").sum()) if total else 0
    history_only = int((audit["verification_status"] == "history_only_or_metadata_inconclusive").sum()) if total else 0
    failed = total - verified - history_only
    return {
        "candidate_count": total,
        "yahoo_equity_verified_count": verified,
        "history_only_or_metadata_inconclusive_count": history_only,
        "unverified_count": failed,
        "verified_share_of_candidates": round(verified / total, 4) if total else None,
        "coverage_claim": "candidate_list_only_not_exchange_completeness",
        "warning": (
            "Yahoo ticker verification cannot establish the complete NSE listing universe. "
            "The result measures only the supplied candidate list."
        ),
    }


def load_active_universe(csv_path: str | Path) -> pd.DataFrame:
    """Load only explicitly promoted research securities; never fall back to seed candidates."""
    frame = pd.read_csv(csv_path, dtype=str).fillna("")
    required = REQUIRED_COLUMNS | {"sector", "industry", "sector_model", "promoted_at_utc", "approved_by"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Active universe is missing required approval columns: {sorted(missing)}")
    frame["symbol"] = frame["symbol"].str.strip().str.upper()
    frame["yahoo_ticker"] = frame["yahoo_ticker"].str.strip().str.upper()
    frame["exchange"] = frame["exchange"].str.strip().str.upper()
    frame["verification_status"] = frame["verification_status"].str.strip().str.lower()
    frame = frame[
        (frame["yahoo_ticker"] != "")
        & (frame["exchange"] == "NSE")
        & (frame["verification_status"] == "approved_for_research")
        & frame["promoted_at_utc"].str.strip().ne("")
        & frame["approved_by"].str.strip().ne("")
    ].copy()
    frame = frame[frame["yahoo_ticker"].str.endswith(".NS")]
    if frame["yahoo_ticker"].duplicated().any():
        duplicates = sorted(frame.loc[frame["yahoo_ticker"].duplicated(keep=False), "yahoo_ticker"].unique())
        raise ValueError(f"Active universe contains duplicate Yahoo tickers: {duplicates}")
    if frame["yahoo_ticker"].eq("").any() or not frame["yahoo_ticker"].str.endswith(".NS").all():
        raise ValueError("Active universe contains blank or non-.NS Yahoo tickers")
    if frame[["sector", "industry", "sector_model"]].apply(lambda col: col.str.strip().eq("")).any().any():
        raise ValueError("Active universe contains missing sector, industry or sector-model classifications")
    if frame.empty:
        raise ValueError(
            "Active research universe is empty. Verify candidates, complete manual reviews, "
            "and explicitly promote eligible Yahoo tickers before running research engines."
        )
    return frame
