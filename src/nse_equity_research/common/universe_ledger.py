"""Historical Yahoo screener candidate observations and reconciliation.

This ledger records what Yahoo's bounded screener returned on each run. It is
not an exchange security master and absence from a run is never interpreted as
delisting.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

OBSERVATION_COLUMNS = [
    "run_id", "observed_at_utc", "symbol", "company_name", "yahoo_ticker",
    "yahoo_exchange", "quote_type", "currency", "sector", "industry", "market_cap",
    "candidate_source",
]
REGISTRY_COLUMNS = [
    "symbol", "company_name", "yahoo_ticker", "first_seen_utc", "last_seen_utc",
    "runs_seen", "consecutive_runs_absent", "observed_in_latest_run",
    "yahoo_exchange", "quote_type", "currency", "sector", "industry", "market_cap",
    "metadata_change_flag", "candidate_status",
]


def _read_csv(path: Path, columns: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=columns)
    frame = pd.read_csv(path, dtype=str).fillna("")
    for column in columns:
        if column not in frame:
            frame[column] = ""
    return frame[columns]


def _normalise_ticker(value: object) -> str:
    return str(value or "").strip().upper()


def reconcile_discovery_run(
    discovery_csv: str | Path,
    ledger_dir: str | Path,
    *,
    run_id: str | None = None,
    observed_at: datetime | None = None,
    summary: dict | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Append one discovery observation and rebuild the latest candidate registry.

    Existing observations are immutable by (run_id, yahoo_ticker). Re-running
    the same input with the same run_id is idempotent.
    """
    source = Path(discovery_csv)
    if not source.exists():
        raise FileNotFoundError(source)
    incoming = pd.read_csv(source, dtype=str).fillna("")
    required = {"yahoo_ticker"}
    if not required.issubset(incoming.columns):
        raise ValueError("Discovery CSV must contain yahoo_ticker")

    timestamp = (observed_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    effective_run_id = str(run_id or timestamp.replace(":", "").replace("-", ""))
    out_dir = Path(ledger_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    observations_path = out_dir / "candidate_observations.csv"
    registry_path = out_dir / "candidate_registry.csv"

    for column in OBSERVATION_COLUMNS:
        if column not in incoming:
            incoming[column] = ""
    incoming = incoming.copy()
    incoming["yahoo_ticker"] = incoming["yahoo_ticker"].map(_normalise_ticker)
    incoming["run_id"] = effective_run_id
    incoming["observed_at_utc"] = timestamp
    if not incoming["candidate_source"].astype(str).str.strip().any():
        incoming["candidate_source"] = "Yahoo Finance India equity screener"

    malformed = incoming[
        (incoming["yahoo_ticker"] == "")
        | (~incoming["yahoo_ticker"].str.endswith(".NS"))
        | (incoming["yahoo_ticker"].str.len() <= 3)
    ].copy()
    valid = incoming.drop(index=malformed.index).copy()
    duplicate_count = int(valid["yahoo_ticker"].duplicated(keep="first").sum())
    valid = valid.drop_duplicates("yahoo_ticker", keep="first")

    observations = _read_csv(observations_path, OBSERVATION_COLUMNS)
    prior_run_count = int(observations["run_id"].nunique())
    before_tickers = set(observations["yahoo_ticker"].map(_normalise_ticker))
    same_run = observations["run_id"].eq(effective_run_id)
    observations = observations.loc[~same_run].copy()
    observations = pd.concat([observations, valid[OBSERVATION_COLUMNS]], ignore_index=True)
    observations = observations.drop_duplicates(["run_id", "yahoo_ticker"], keep="last")
    observations = observations.sort_values(["observed_at_utc", "yahoo_ticker"]).reset_index(drop=True)
    observations.to_csv(observations_path, index=False)

    prior_registry = _read_csv(registry_path, REGISTRY_COLUMNS)
    prior_meta = {
        row["yahoo_ticker"]: row
        for row in prior_registry.to_dict(orient="records")
    }
    current_tickers = set(valid["yahoo_ticker"])
    all_tickers = sorted(before_tickers | current_tickers)
    records: list[dict] = []
    metadata_fields = ["company_name", "yahoo_exchange", "quote_type", "currency", "sector", "industry"]
    for ticker in all_tickers:
        history = observations.loc[observations["yahoo_ticker"] == ticker].sort_values("observed_at_utc")
        latest = history.iloc[-1].to_dict()
        old = prior_meta.get(ticker, {})
        changed = any(
            str(old.get(field, "")).strip() and str(latest.get(field, "")).strip()
            and str(old.get(field, "")).strip().casefold() != str(latest.get(field, "")).strip().casefold()
            for field in metadata_fields
        )
        ticker_history = observations.loc[observations["yahoo_ticker"] == ticker]
        run_order = observations[["run_id", "observed_at_utc"]].drop_duplicates().sort_values("observed_at_utc")
        observed_latest = ticker in current_tickers
        runs_seen = int(ticker_history["run_id"].nunique())
        # Consecutive absence is measured only against recorded discovery runs.
        absent_streak = 0
        if not observed_latest:
            for run in reversed(run_order["run_id"].tolist()):
                if run in set(ticker_history["run_id"]):
                    break
                absent_streak += 1
        records.append({
            "symbol": str(latest.get("symbol", "") or ticker.removesuffix(".NS")),
            "company_name": str(latest.get("company_name", "")),
            "yahoo_ticker": ticker,
            "first_seen_utc": str(ticker_history.iloc[0]["observed_at_utc"]),
            "last_seen_utc": str(ticker_history.iloc[-1]["observed_at_utc"]),
            "runs_seen": runs_seen,
            "consecutive_runs_absent": absent_streak,
            "observed_in_latest_run": observed_latest,
            "yahoo_exchange": str(latest.get("yahoo_exchange", "")),
            "quote_type": str(latest.get("quote_type", "")),
            "currency": str(latest.get("currency", "")),
            "sector": str(latest.get("sector", "")),
            "industry": str(latest.get("industry", "")),
            "market_cap": str(latest.get("market_cap", "")),
            "metadata_change_flag": bool(changed),
            "candidate_status": "observed_latest_run" if observed_latest else "not_observed_latest_run",
        })
    registry = pd.DataFrame(records, columns=REGISTRY_COLUMNS)
    registry.to_csv(registry_path, index=False)

    new_count = len(current_tickers - before_tickers)
    prior_registry_tickers = set(prior_registry.get("yahoo_ticker", pd.Series(dtype=str)).astype(str))
    returning_count = sum(
        1 for ticker in current_tickers & before_tickers
        if ticker in prior_registry_tickers
        and str(prior_meta.get(ticker, {}).get("observed_in_latest_run", "")).casefold() in {"false", "0"}
    )
    reported_total = (summary or {}).get("reported_total")
    raw_count = (summary or {}).get("raw_quote_count")
    page_limit_reached = bool((summary or {}).get("page_limit_reached", False))
    diagnostics = {
        "run_id": effective_run_id,
        "observed_at_utc": timestamp,
        "input_rows": len(incoming),
        "valid_unique_candidates": len(valid),
        "malformed_or_non_ns_rows": len(malformed),
        "duplicate_ticker_rows": duplicate_count,
        "new_candidates_this_run": int(new_count),
        "returning_candidates_this_run": int(returning_count),
        "not_observed_latest_run": int((~registry["observed_in_latest_run"].astype(bool)).sum()) if not registry.empty else 0,
        "historical_candidate_count": int(registry["yahoo_ticker"].nunique()) if not registry.empty else 0,
        "recorded_discovery_run_count": int(observations["run_id"].nunique()),
        "reported_total": reported_total,
        "raw_quote_count": raw_count,
        "page_limit_reached": page_limit_reached,
        "reported_total_exceeds_raw_quote_count": (
            int(reported_total) > int(raw_count)
            if reported_total is not None and raw_count is not None else None
        ),
        "coverage_claim": "historical_yahoo_screener_candidate_inventory_not_complete_nse_universe",
        "absence_interpretation": "not_observed_in_latest_yahoo_screener_run_not_delisting_evidence",
        "observations_file": str(observations_path),
        "registry_file": str(registry_path),
        "prior_distinct_run_count": prior_run_count,
    }
    report_path = out_dir / f"reconciliation_{effective_run_id}.json"
    import json
    report_path.write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
    return registry, diagnostics
