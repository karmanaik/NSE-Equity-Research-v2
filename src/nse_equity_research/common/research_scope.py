"""Auditable research-universe snapshots and point-in-time scope disclosures.

Snapshots record only the approved Yahoo candidate universe observed on capture
 dates. They do not reconstruct all historical NSE constituents or prove that
 securities absent from the approved subset were not investable at a past date.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd

SNAPSHOT_COLUMNS = [
    "snapshot_id", "snapshot_at_utc", "snapshot_source", "snapshot_scope",
    "yahoo_ticker", "company_name", "sector", "industry", "sector_model",
    "verification_status", "approved_by", "approval_notes", "issuer_identity_key",
]
CROSSWALK_COLUMNS = [
    "yahoo_ticker", "issuer_identity_key", "valid_from", "valid_to",
    "relationship_type", "review_status", "reviewer", "reviewed_at_utc", "notes",
]


def capture_current_universe_snapshot(
    active_universe: pd.DataFrame,
    existing_snapshots: pd.DataFrame | None = None,
    *,
    captured_at: datetime | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Append a timestamped snapshot of the current approved universe.

    Historical dates cannot be supplied as a CLI backdating option. The
    function accepts captured_at for deterministic tests only; callers should
    use its UTC default in production.
    """
    if active_universe is None or active_universe.empty:
        raise ValueError("Cannot capture an empty active universe.")
    required = {"yahoo_ticker", "company_name", "sector", "industry", "sector_model",
                "verification_status", "approved_by", "approval_notes"}
    missing = sorted(required - set(active_universe.columns))
    if missing:
        raise ValueError("Active universe missing required columns: " + ", ".join(missing))

    timestamp = captured_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        raise ValueError("Snapshot timestamp must be timezone-aware.")
    timestamp = timestamp.astimezone(UTC)
    snapshot_id = timestamp.strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid4().hex[:8]

    rows = []
    for row in active_universe.to_dict(orient="records"):
        ticker = str(row.get("yahoo_ticker", "")).strip().upper()
        if not ticker:
            raise ValueError("Active universe contains a blank Yahoo ticker.")
        rows.append({
            "snapshot_id": snapshot_id,
            "snapshot_at_utc": timestamp.isoformat(),
            "snapshot_source": "local_active_universe_capture",
            "snapshot_scope": "approved_yahoo_subset_not_complete_nse_master",
            "yahoo_ticker": ticker,
            "company_name": _text(row.get("company_name")),
            "sector": _text(row.get("sector")),
            "industry": _text(row.get("industry")),
            "sector_model": _text(row.get("sector_model")),
            "verification_status": _text(row.get("verification_status")),
            "approved_by": _text(row.get("approved_by")),
            "approval_notes": _text(row.get("approval_notes")),
            "issuer_identity_key": "",
        })
    new_rows = pd.DataFrame(rows, columns=SNAPSHOT_COLUMNS)
    if new_rows["yahoo_ticker"].duplicated().any():
        raise ValueError("Active universe contains duplicate Yahoo tickers.")
    existing = _with_columns(existing_snapshots, SNAPSHOT_COLUMNS)
    combined = pd.concat([existing, new_rows], ignore_index=True)
    audit = audit_membership_snapshots(combined)
    if audit["status"] == "INVALID":
        raise ValueError("Snapshot ledger validation failed: " + "; ".join(audit["issues"]))
    return combined, {
        "snapshot_id": snapshot_id,
        "snapshot_at_utc": timestamp.isoformat(),
        "ticker_count": len(new_rows),
        "scope": "approved Yahoo subset only; not a complete or certified NSE universe",
        "ledger_audit": audit,
    }


def audit_membership_snapshots(snapshots: pd.DataFrame | None) -> dict[str, Any]:
    frame = _with_columns(snapshots, SNAPSHOT_COLUMNS)
    issues: list[str] = []
    if frame.empty:
        return {"status": "EMPTY", "snapshot_count": 0, "row_count": 0,
                "first_snapshot_at_utc": None, "last_snapshot_at_utc": None,
                "issues": [], "limitations": _scope_limitations()}
    parsed = pd.to_datetime(frame["snapshot_at_utc"], utc=True, errors="coerce")
    if parsed.isna().any():
        issues.append("unparseable_snapshot_timestamp")
    if frame["snapshot_id"].astype(str).str.strip().eq("").any():
        issues.append("blank_snapshot_id")
    if frame["yahoo_ticker"].astype(str).str.strip().eq("").any():
        issues.append("blank_snapshot_ticker")
    if frame.duplicated(["snapshot_id", "yahoo_ticker"]).any():
        issues.append("duplicate_ticker_within_snapshot")
    for snapshot_id, group in frame.groupby("snapshot_id", dropna=False):
        times = pd.to_datetime(group["snapshot_at_utc"], utc=True, errors="coerce").dropna().unique()
        if len(times) > 1:
            issues.append(f"inconsistent_timestamp_within_snapshot:{snapshot_id}")
    valid_times = parsed.dropna()
    return {
        "status": "INVALID" if issues else "VALID",
        "snapshot_count": int(frame["snapshot_id"].nunique()),
        "row_count": len(frame),
        "first_snapshot_at_utc": valid_times.min().isoformat() if not valid_times.empty else None,
        "last_snapshot_at_utc": valid_times.max().isoformat() if not valid_times.empty else None,
        "issues": list(dict.fromkeys(issues)),
        "limitations": _scope_limitations(),
    }


def audit_identity_crosswalk(crosswalk: pd.DataFrame | None) -> dict[str, Any]:
    frame = _with_columns(crosswalk, CROSSWALK_COLUMNS)
    if frame.empty:
        return {"status": "NOT_ESTABLISHED", "rows": 0, "approved_rows": 0,
                "issues": [], "note": "Ticker aliases and issuer continuity are not inferred automatically."}
    issues: list[str] = []
    for idx, row in frame.iterrows():
        if str(row.get("review_status", "")).strip().casefold() != "approved":
            continue
        for field in ("yahoo_ticker", "issuer_identity_key", "valid_from", "relationship_type",
                      "reviewer", "reviewed_at_utc", "notes"):
            if not _text(row.get(field)):
                issues.append(f"approved_row_{idx}_missing_{field}")
        start = pd.to_datetime(row.get("valid_from"), errors="coerce")
        end_text = _text(row.get("valid_to"))
        end = pd.to_datetime(end_text, errors="coerce") if end_text else pd.NaT
        if pd.isna(start):
            issues.append(f"approved_row_{idx}_invalid_valid_from")
        if end_text and pd.isna(end):
            issues.append(f"approved_row_{idx}_invalid_valid_to")
        if not pd.isna(start) and not pd.isna(end) and end < start:
            issues.append(f"approved_row_{idx}_validity_range_reversed")
        reviewed = pd.to_datetime(row.get("reviewed_at_utc"), utc=True, errors="coerce")
        if pd.isna(reviewed):
            issues.append(f"approved_row_{idx}_invalid_reviewed_at_utc")
    approved_frame = frame[frame["review_status"].astype(str).str.casefold().eq("approved")].copy()
    if not approved_frame.empty:
        approved_frame["_start"] = pd.to_datetime(approved_frame["valid_from"], errors="coerce")
        approved_frame["_end"] = pd.to_datetime(approved_frame["valid_to"], errors="coerce")
        for ticker, group in approved_frame.groupby(approved_frame["yahoo_ticker"].astype(str).str.upper()):
            group = group.sort_values("_start")
            previous_end = None
            for idx, row in group.iterrows():
                start = row["_start"]
                end = row["_end"]
                if pd.isna(start):
                    continue
                if previous_end is None:
                    previous_end = end
                    continue
                if pd.isna(previous_end) or start <= previous_end:
                    issues.append(f"overlapping_approved_validity_periods:{ticker}")
                    break
                previous_end = end
    approved = int(frame["review_status"].astype(str).str.casefold().eq("approved").sum())
    return {"status": "INVALID" if issues else "PRESENT_REQUIRES_MANUAL_VALIDATION",
            "rows": len(frame), "approved_rows": approved,
            "issues": list(dict.fromkeys(issues)),
            "note": "Crosswalk is an audit aid only; it does not merge tickers or alter price history."}


def assess_point_in_time_scope(
    period_start: str | pd.Timestamp,
    period_end: str | pd.Timestamp,
    snapshots: pd.DataFrame | None,
    crosswalk: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Describe available snapshot observations without claiming full PIT control."""
    start = pd.to_datetime(period_start, errors="coerce", utc=True)
    end = pd.to_datetime(period_end, errors="coerce", utc=True)
    if pd.isna(start) or pd.isna(end) or end < start:
        raise ValueError("Invalid research period; expected start <= end.")
    frame = _with_columns(snapshots, SNAPSHOT_COLUMNS)
    audit = audit_membership_snapshots(frame)
    identity = audit_identity_crosswalk(crosswalk)
    if audit["status"] == "INVALID":
        status = "SNAPSHOT_LEDGER_INVALID"
        in_period = pd.DataFrame()
    elif frame.empty:
        status = "NO_HISTORICAL_SNAPSHOTS"
        in_period = frame
    else:
        times = pd.to_datetime(frame["snapshot_at_utc"], utc=True, errors="coerce")
        in_period = frame.loc[times.between(start, end, inclusive="both")].copy()
        status = "SNAPSHOT_OBSERVATIONS_ONLY" if not in_period.empty else "CURRENT_UNIVERSE_RETROSPECTIVE"
    dates = pd.to_datetime(in_period["snapshot_at_utc"], utc=True, errors="coerce") if not in_period.empty else pd.Series(dtype="datetime64[ns, UTC]")
    return {
        "status": status,
        "research_period_start": start.isoformat(),
        "research_period_end": end.isoformat(),
        "snapshot_observation_count_in_period": int(in_period["snapshot_id"].nunique()) if not in_period.empty else 0,
        "snapshot_row_count_in_period": len(in_period),
        "first_snapshot_observation_in_period": dates.min().isoformat() if not dates.empty else None,
        "last_snapshot_observation_in_period": dates.max().isoformat() if not dates.empty else None,
        "snapshot_ledger_audit": audit,
        "issuer_identity_crosswalk_audit": identity,
        "point_in_time_controlled": False,
        "survivorship_bias_controlled": False,
        "interpretation": (
            "Snapshots are observations of this project's approved Yahoo subset only. They do not establish full NSE membership, delisted-security coverage, or membership between capture dates."
        ),
        "required_for_stronger_controls": [
            "A complete, independently sourced historical security master including delisted securities.",
            "Effective-dated listing, delisting, ticker-change and issuer-identity records with reviewed provenance.",
            "Point-in-time sector classifications and index/universe membership where relevant.",
            "Fundamental publication/availability timestamps before using historical fundamentals in a backtest.",
        ],
    }


def load_csv_if_exists(path: str | Path) -> pd.DataFrame:
    file_path = Path(path)
    return pd.read_csv(file_path) if file_path.exists() else pd.DataFrame()


def _with_columns(frame: pd.DataFrame | None, columns: list[str]) -> pd.DataFrame:
    result = frame.copy() if frame is not None else pd.DataFrame()
    for column in columns:
        if column not in result.columns:
            result[column] = pd.Series(dtype="object")
    return result[columns]


def _text(value: Any) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def _scope_limitations() -> list[str]:
    return [
        "The approved universe is a Yahoo-verified subset, not a complete NSE security master.",
        "A snapshot records only the tickers present on its capture date; absence is not proof of delisting or non-existence.",
        "Snapshots do not reconstruct membership between capture dates or before the first capture.",
        "Ticker changes and issuer continuity require reviewed effective-dated identity records; no automatic alias merging is performed.",
    ]
