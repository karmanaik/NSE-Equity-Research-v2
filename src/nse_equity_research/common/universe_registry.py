"""Rotating Yahoo ticker verification queue and conservative universe readiness audits."""
from __future__ import annotations

import re
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

REGISTRY_COLUMNS = [
    "symbol", "company_name", "yahoo_ticker", "sector", "industry",
    "first_seen_at_utc", "last_checked_at_utc", "next_check_at_utc",
    "attempt_count", "failure_streak", "last_verification_status",
    "last_history_status", "last_metadata_status", "last_message",
    "company_name_key", "name_change_flag", "possible_alias_group",
    "yahoo_quote_type", "yahoo_currency", "yahoo_exchange", "yahoo_company_name",
    "prepromotion_history_status", "prepromotion_history_rows",
    "prepromotion_history_checked_at_utc", "prepromotion_history_error",
]

REFRESH_DAYS = {
    "yahoo_equity_verified": 30,
    "history_only_or_metadata_inconclusive": 7,
    "unverified": 3,
    "error": 1,
}


def _utc(value: datetime | None = None) -> datetime:
    current = value or datetime.now(UTC)
    if current.tzinfo is None:
        raise ValueError("Universe registry timestamps must be timezone-aware")
    return current.astimezone(UTC)


def normalize_company_name(value: Any) -> str:
    """Create a conservative comparison key; never use it as a legal issuer identifier."""
    text = str(value or "").casefold()
    text = re.sub(r"&", " and ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = [token for token in text.split() if token not in {
        "limited", "ltd", "incorporated", "inc", "corporation", "corp", "company", "co"
    }]
    return " ".join(tokens).strip()


def load_registry(path: str | Path) -> pd.DataFrame:
    file_path = Path(path)
    if not file_path.exists():
        return pd.DataFrame(columns=REGISTRY_COLUMNS)
    frame = pd.read_csv(file_path, dtype=str).fillna("")
    for column in REGISTRY_COLUMNS:
        if column not in frame:
            frame[column] = ""
    return frame[REGISTRY_COLUMNS].drop_duplicates("yahoo_ticker", keep="last").reset_index(drop=True)


def _atomic_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", suffix=".tmp", dir=path.parent, delete=False) as stream:
        temp_path = Path(stream.name)
        frame.to_csv(stream, index=False)
    temp_path.replace(path)


def build_verification_queue(
    candidates: pd.DataFrame,
    registry: pd.DataFrame,
    *,
    now: datetime | None = None,
    batch_size: int = 20,
    history_refresh_days: int = 7,
) -> pd.DataFrame:
    if not 1 <= int(batch_size) <= 100:
        raise ValueError("batch_size must be between 1 and 100")
    if int(history_refresh_days) < 1:
        raise ValueError("history_refresh_days must be at least 1")
    instant = _utc(now)
    previous = {
        str(row["yahoo_ticker"]).upper(): row
        for row in registry.to_dict(orient="records")
        if str(row.get("yahoo_ticker", "")).strip()
    }
    due: list[dict] = []
    for candidate in candidates.to_dict(orient="records"):
        ticker = str(candidate.get("yahoo_ticker") or "").strip().upper()
        if not ticker.endswith(".NS"):
            continue
        old = previous.get(ticker, {})
        history_status = str(old.get("prepromotion_history_status") or "").strip()
        history_checked = str(old.get("prepromotion_history_checked_at_utc") or "").strip()
        history_due = False
        if str(old.get("last_verification_status") or "") == "yahoo_equity_verified":
            if history_status != "success" or not history_checked:
                history_due = True
            else:
                try:
                    checked_at = datetime.fromisoformat(history_checked)
                    if checked_at.tzinfo is None:
                        checked_at = checked_at.replace(tzinfo=UTC)
                    history_due = (instant - checked_at.astimezone(UTC)).total_seconds() >= history_refresh_days * 86400
                except ValueError:
                    history_due = True
        next_check = str(old.get("next_check_at_utc") or "").strip()
        identity_due = True
        if next_check:
            try:
                due_at = datetime.fromisoformat(next_check)
                if due_at.tzinfo is None:
                    due_at = due_at.replace(tzinfo=UTC)
                identity_due = due_at.astimezone(UTC) <= instant
            except ValueError:
                identity_due = True  # Malformed schedule is due for repair, not silently skipped.
        if not identity_due and not history_due:
            continue
        due.append({
            "symbol": str(candidate.get("symbol") or ticker[:-3]).strip().upper(),
            "company_name": str(candidate.get("company_name") or "").strip(),
            "yahoo_ticker": ticker,
            "previous_status": str(old.get("last_verification_status") or "never_checked"),
            "last_checked_at_utc": str(old.get("last_checked_at_utc") or ""),
            "attempt_count": int(old.get("attempt_count") or 0),
            "prepromotion_history_status": history_status,
            "identity_verification_due": identity_due,
        })
    due.sort(key=lambda row: (row["last_checked_at_utc"] != "", row["last_checked_at_utc"], row["yahoo_ticker"]))
    return pd.DataFrame(due[: int(batch_size)], columns=[
        "symbol", "company_name", "yahoo_ticker", "previous_status", "last_checked_at_utc",
        "attempt_count", "prepromotion_history_status", "identity_verification_due"
    ])


def record_verification(
    registry: pd.DataFrame,
    candidate: dict,
    result: dict,
    *,
    now: datetime | None = None,
    refresh_days: dict[str, int] | None = None,
) -> pd.DataFrame:
    instant = _utc(now)
    ticker = str(candidate.get("yahoo_ticker") or result.get("yahoo_ticker") or "").strip().upper()
    if not ticker:
        raise ValueError("Cannot record a verification without a Yahoo ticker")
    frame = registry.copy()
    for column in REGISTRY_COLUMNS:
        if column not in frame:
            frame[column] = ""
    existing_rows = frame.index[frame["yahoo_ticker"].astype(str).str.upper() == ticker].tolist()
    old = frame.loc[existing_rows[-1]].to_dict() if existing_rows else {}
    status = str(result.get("verification_status") or "error")
    if status == "unverified" and (
        result.get("history_status") == "error" or result.get("metadata_status") == "error"
    ):
        status = "error"
    if status not in REFRESH_DAYS:
        status = "error"
    refresh = {**REFRESH_DAYS, **(refresh_days or {})}
    company_name = str(result.get("company_name_yahoo") or candidate.get("company_name") or old.get("company_name") or "").strip()
    old_name = str(old.get("company_name") or "").strip()
    name_key = normalize_company_name(company_name)
    changed = bool(old_name and company_name and normalize_company_name(old_name) != name_key)
    attempts = int(old.get("attempt_count") or 0) + 1
    failure_streak = 0 if status == "yahoo_equity_verified" else int(old.get("failure_streak") or 0) + 1
    next_check = instant + timedelta(days=max(1, int(refresh.get(status, 1))))
    row = {
        "symbol": str(candidate.get("symbol") or ticker[:-3]).strip().upper(),
        "company_name": company_name,
        "yahoo_ticker": ticker,
        "sector": str(result.get("sector") or candidate.get("sector") or old.get("sector") or "").strip(),
        "industry": str(result.get("industry") or candidate.get("industry") or old.get("industry") or "").strip(),
        "first_seen_at_utc": str(old.get("first_seen_at_utc") or instant.isoformat()),
        "last_checked_at_utc": instant.isoformat(),
        "next_check_at_utc": next_check.isoformat(),
        "attempt_count": str(attempts),
        "failure_streak": str(failure_streak),
        "last_verification_status": status,
        "last_history_status": str(result.get("history_status") or ""),
        "last_metadata_status": str(result.get("metadata_status") or ""),
        "last_message": str(result.get("verification_message") or "")[:500],
        "company_name_key": name_key,
        "name_change_flag": "possible_company_name_change_review" if changed else str(old.get("name_change_flag") or ""),
        "possible_alias_group": "",
        "yahoo_quote_type": str(result.get("quote_type") or old.get("yahoo_quote_type") or "").upper(),
        "yahoo_currency": str(result.get("currency") or old.get("yahoo_currency") or "").upper(),
        "yahoo_exchange": str(result.get("exchange") or old.get("yahoo_exchange") or "").upper(),
        "yahoo_company_name": str(result.get("company_name_yahoo") or old.get("yahoo_company_name") or "").strip(),
        "prepromotion_history_status": str(old.get("prepromotion_history_status") or ""),
        "prepromotion_history_rows": str(old.get("prepromotion_history_rows") or ""),
        "prepromotion_history_checked_at_utc": str(old.get("prepromotion_history_checked_at_utc") or ""),
        "prepromotion_history_error": str(old.get("prepromotion_history_error") or ""),
    }
    if existing_rows:
        frame = frame.drop(index=existing_rows)
    frame = pd.concat([frame, pd.DataFrame([row])], ignore_index=True)
    return frame[REGISTRY_COLUMNS].drop_duplicates("yahoo_ticker", keep="last").reset_index(drop=True)



def record_candidate_history(
    registry: pd.DataFrame,
    ticker: str,
    result: dict,
    *,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Record pre-promotion history capture independently from Yahoo identity verification."""
    instant = _utc(now)
    symbol = str(ticker).strip().upper()
    frame = registry.copy()
    for column in REGISTRY_COLUMNS:
        if column not in frame:
            frame[column] = ""
    matches = frame.index[frame["yahoo_ticker"].astype(str).str.upper() == symbol].tolist()
    if not matches:
        raise ValueError(f"Cannot record candidate history for unknown registry ticker: {symbol}")
    idx = matches[-1]
    frame.loc[idx, "prepromotion_history_status"] = str(result.get("status") or "error")
    frame.loc[idx, "prepromotion_history_rows"] = str(result.get("rows_written") or 0)
    frame.loc[idx, "prepromotion_history_checked_at_utc"] = instant.isoformat()
    frame.loc[idx, "prepromotion_history_error"] = str(result.get("error") or "")[:500]
    return frame[REGISTRY_COLUMNS].drop_duplicates("yahoo_ticker", keep="last").reset_index(drop=True)


def enrich_alias_flags(registry: pd.DataFrame) -> pd.DataFrame:
    """Flag normalized-name collisions for manual review; never merge or exclude them."""
    frame = registry.copy()
    if frame.empty:
        for column in ["name_change_flag", "possible_alias_group"]:
            if column not in frame:
                frame[column] = ""
        return frame
    if "company_name_key" not in frame:
        frame["company_name_key"] = frame.get("company_name", "").map(normalize_company_name)
    frame["possible_alias_group"] = ""
    valid = frame[frame["company_name_key"].astype(str).str.len() >= 5]
    for key, group in valid.groupby("company_name_key"):
        tickers = sorted(set(group["yahoo_ticker"].astype(str)))
        if len(tickers) > 1:
            frame.loc[group.index, "possible_alias_group"] = "name_match_review:" + "|".join(tickers)
    return frame


def classify_sector_model(sector: str, industry: str, mapping: dict) -> str:
    haystack = f"{sector or ''} {industry or ''}".casefold()
    for model, keywords in (mapping.get("models") or {}).items():
        if any(str(keyword).casefold() in haystack for keyword in keywords):
            return str(model)
    return "unclassified"


def build_universe_readiness_report(
    registry: pd.DataFrame,
    *,
    sector_mapping: dict | None = None,
    history_coverage: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, dict]:
    frame = registry.copy()
    if frame.empty:
        summary = {
            "registry_count": 0, "verified_count": 0, "unverified_count": 0,
            "sector_known_count": 0, "industry_known_count": 0,
            "possible_alias_ticker_count": 0, "company_name_change_count": 0,
            "coverage_claim": "registry_status_only_not_nse_listing_completeness",
        }
        return frame, summary
    frame = enrich_alias_flags(frame)
    mapping = sector_mapping or {}
    frame["sector_model"] = frame.apply(
        lambda row: classify_sector_model(str(row.get("sector", "")), str(row.get("industry", "")), mapping),
        axis=1,
    )
    frame["history_coverage_status"] = "not_audited"
    if history_coverage is not None and not history_coverage.empty and "yahoo_ticker" in history_coverage:
        history_columns = [column for column in ["yahoo_ticker", "coverage_status", "rows", "last_trade_date"] if column in history_coverage]
        history = history_coverage[history_columns].drop_duplicates("yahoo_ticker", keep="last").rename(
            columns={"coverage_status": "history_coverage_status", "rows": "history_rows", "last_trade_date": "history_last_trade_date"}
        )
        frame = frame.drop(columns=[column for column in ["history_rows", "history_last_trade_date", "history_coverage_status"] if column in frame], errors="ignore")
        frame = frame.merge(history, on="yahoo_ticker", how="left")
        if "history_coverage_status" not in frame:
            frame["history_coverage_status"] = "not_audited"
        else:
            frame["history_coverage_status"] = frame["history_coverage_status"].fillna("not_audited")
    def readiness_status(row: pd.Series) -> str:
        history_status = str(row.get("history_coverage_status") or "not_audited")
        verification = str(row.get("last_verification_status") or "never_checked")
        if history_status == "stale_history":
            return "stale_history_review"
        if verification == "yahoo_equity_verified" and history_status == "history_available_quality_checks_passed":
            return "yahoo_verified_with_history_quality_pass"
        if verification == "yahoo_equity_verified":
            return "yahoo_verified_history_not_audited"
        if verification == "history_only_or_metadata_inconclusive":
            return "history_found_identity_metadata_inconclusive"
        if verification == "unverified" and row.get("last_history_status") in {"empty", "error"}:
            return "provider_data_unavailable_or_symbol_unsupported_not_confirmed"
        if verification == "error":
            return "provider_error_retry_due"
        return "verification_required_or_inconclusive"

    frame["universe_readiness_status"] = frame.apply(readiness_status, axis=1)
    summary = {
        "registry_count": len(frame),
        "universe_readiness_status_counts": {str(k): int(v) for k, v in frame["universe_readiness_status"].value_counts().to_dict().items()},
        "verified_count": int((frame["last_verification_status"] == "yahoo_equity_verified").sum()),
        "history_only_or_inconclusive_count": int((frame["last_verification_status"] == "history_only_or_metadata_inconclusive").sum()),
        "unverified_count": int((~frame["last_verification_status"].isin(["yahoo_equity_verified", "history_only_or_metadata_inconclusive"])).sum()),
        "sector_known_count": int(frame["sector"].astype(str).str.strip().ne("").sum()),
        "industry_known_count": int(frame["industry"].astype(str).str.strip().ne("").sum()),
        "sector_model_counts": {str(k): int(v) for k, v in frame["sector_model"].value_counts().to_dict().items()},
        "possible_alias_ticker_count": int(frame["possible_alias_group"].astype(str).str.startswith("name_match_review:").sum()),
        "company_name_change_count": int(frame["name_change_flag"].astype(str).str.len().gt(0).sum()),
        "history_coverage_counts": {str(k): int(v) for k, v in frame["history_coverage_status"].value_counts().to_dict().items()},
        "coverage_claim": "registry_status_only_not_nse_listing_completeness",
        "warnings": [
            "Yahoo verification does not certify current NSE listing status.",
            "Company-name matches are heuristic review flags, not proof of duplicate issuers or ticker renames.",
            "Delisted and unsupported symbols cannot be conclusively distinguished from Yahoo data absence alone.",
            "Sector models are keyword mappings and require manual review; unclassified values are retained.",
        ],
    }
    return frame, summary


def load_sector_mapping(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def save_registry(registry: pd.DataFrame, path: str | Path) -> None:
    frame = enrich_alias_flags(registry)
    _atomic_csv(frame[REGISTRY_COLUMNS], Path(path))
