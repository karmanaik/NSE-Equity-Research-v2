
"""Historical Yahoo screener candidate observations and reconciliation.

This ledger records bounded Yahoo screener observations, not an exchange
security master. Missing observations are never interpreted as delisting.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

OBSERVATION_COLUMNS = [
    "run_id",
    "observed_at_utc",
    "run_complete",
    "symbol",
    "company_name",
    "yahoo_ticker",
    "yahoo_exchange",
    "quote_type",
    "currency",
    "sector",
    "industry",
    "market_cap",
    "candidate_source",
]

REGISTRY_COLUMNS = [
    "symbol",
    "company_name",
    "yahoo_ticker",
    "first_seen_utc",
    "last_seen_utc",
    "runs_seen",
    "consecutive_runs_absent",
    "observed_in_latest_run",
    "yahoo_exchange",
    "quote_type",
    "currency",
    "sector",
    "industry",
    "market_cap",
    "metadata_change_flag",
    "candidate_status",
]

REGISTRY_STRING_COLUMNS = [
    "symbol",
    "company_name",
    "yahoo_ticker",
    "first_seen_utc",
    "last_seen_utc",
    "yahoo_exchange",
    "quote_type",
    "currency",
    "sector",
    "industry",
    "market_cap",
    "candidate_status",
]


def _normalise_registry_dtypes(registry: pd.DataFrame) -> pd.DataFrame:
    """Apply consistent registry dtypes to original and replayed data."""
    registry = registry.copy()

    # Match the string dtype inferred by the original registry construction.
    string_dtype = pd.StringDtype(na_value=float("nan"))

    for column in REGISTRY_STRING_COLUMNS:
        if column in registry.columns:
            registry[column] = registry[column].astype(string_dtype)

    return registry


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


def _fingerprint(source: Path, summary: dict) -> str:
    digest = hashlib.sha256()
    digest.update(source.read_bytes())
    digest.update(
        json.dumps(
            summary,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode()
    )
    return digest.hexdigest()


def reconcile_discovery_run(
    discovery_csv: str | Path,
    ledger_dir: str | Path,
    *,
    run_id: str | None = None,
    observed_at: datetime | None = None,
    summary: dict | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Record a discovery run once; replay is stable and conflicting reuse fails."""

    source = Path(discovery_csv)

    if not source.is_file():
        raise FileNotFoundError(source)

    incoming = pd.read_csv(source, dtype=str).fillna("")

    if "yahoo_ticker" not in incoming.columns:
        raise ValueError("Discovery CSV must contain yahoo_ticker")

    supplied_summary = summary or {}
    fingerprint = _fingerprint(source, supplied_summary)

    timestamp_value = observed_at or datetime.now(UTC)

    if timestamp_value.tzinfo is None or timestamp_value.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")

    timestamp = timestamp_value.astimezone(UTC).isoformat()

    effective_run_id = str(
        run_id or timestamp.replace(":", "").replace("-", "")
    )

    # The ID becomes part of two file names, so validate before writing anything.
    if not re.fullmatch(r"[A-Za-z0-9._+-]+", effective_run_id):
        raise ValueError(f"run_id {effective_run_id!r} contains unsupported characters")

    out_dir = Path(ledger_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    observations_path = out_dir / "candidate_observations.csv"
    registry_path = out_dir / "candidate_registry.csv"
    report_path = out_dir / f"reconciliation_{effective_run_id}.json"
    state_path = out_dir / f"run_{effective_run_id}.json"

    observations = _read_csv(
        observations_path,
        OBSERVATION_COLUMNS,
    )

    # Idempotent replay: validate the original input fingerprint and return
    # the existing registry and report without rewriting historical files.
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))

        if state.get("input_fingerprint") != fingerprint:
            raise ValueError(
                f"run_id {effective_run_id!r} already exists "
                "with different input or summary"
            )

        if not report_path.exists():
            raise RuntimeError(
                f"Run state exists but report is missing: {report_path}"
            )

        if registry_path.exists():
            replay_registry = pd.read_csv(registry_path).fillna("")
        else:
            replay_registry = pd.DataFrame(columns=REGISTRY_COLUMNS)

        replay_registry = _normalise_registry_dtypes(replay_registry)

        return (
            replay_registry,
            json.loads(report_path.read_text(encoding="utf-8")),
        )

    if observations["run_id"].eq(effective_run_id).any():
        raise ValueError(
            f"run_id {effective_run_id!r} already exists "
            "without replay metadata; refusing overwrite"
        )

    if not observations.empty:
        latest_recorded = pd.to_datetime(
            observations["observed_at_utc"], format="ISO8601", utc=True
        ).max()
        if pd.Timestamp(timestamp) < latest_recorded:
            raise ValueError(
                "observed_at is older than the latest recorded run; "
                "reconcile runs in chronological order"
            )

    for column in OBSERVATION_COLUMNS:
        if column not in incoming:
            incoming[column] = ""

    incoming = incoming.copy()
    incoming["yahoo_ticker"] = incoming["yahoo_ticker"].map(
        _normalise_ticker
    )
    incoming["run_id"] = effective_run_id
    incoming["observed_at_utc"] = timestamp

    page_limit_reached = bool(
        supplied_summary.get("page_limit_reached", False)
    )

    incoming["run_complete"] = not page_limit_reached

    if not incoming["candidate_source"].astype(str).str.strip().any():
        incoming["candidate_source"] = (
            "Yahoo Finance India equity screener"
        )

    malformed = incoming[
        (incoming["yahoo_ticker"] == "")
        | (~incoming["yahoo_ticker"].str.endswith(".NS"))
        | (incoming["yahoo_ticker"].str.len() <= 3)
    ]

    valid = incoming.drop(index=malformed.index).copy()

    duplicate_count = int(
        valid["yahoo_ticker"].duplicated(keep="first").sum()
    )

    valid = valid.drop_duplicates(
        "yahoo_ticker",
        keep="first",
    )

    prior_run_count = int(observations["run_id"].nunique())

    before_tickers = set(
        observations["yahoo_ticker"].map(_normalise_ticker)
    )

    observations = pd.concat(
        [observations, valid[OBSERVATION_COLUMNS]],
        ignore_index=True,
    )

    observations = observations.drop_duplicates(
        ["run_id", "yahoo_ticker"],
        keep="last",
    )

    observations = observations.sort_values(
        ["observed_at_utc", "run_id", "yahoo_ticker"]
    ).reset_index(drop=True)

    current_tickers = set(valid["yahoo_ticker"])

    prior_registry = _read_csv(
        registry_path,
        REGISTRY_COLUMNS,
    )

    prior_meta = {
        row["yahoo_ticker"]: row
        for row in prior_registry.to_dict(orient="records")
    }

    run_order = (
        observations[
            ["run_id", "observed_at_utc", "run_complete"]
        ]
        .drop_duplicates()
        .sort_values(["observed_at_utc", "run_id"])
    )

    records = []

    metadata_fields = [
        "company_name",
        "yahoo_exchange",
        "quote_type",
        "currency",
        "sector",
        "industry",
    ]

    for ticker in sorted(before_tickers | current_tickers):
        history = observations.loc[
            observations["yahoo_ticker"] == ticker
        ].sort_values(["observed_at_utc", "run_id"])

        latest = history.iloc[-1].to_dict()
        old = prior_meta.get(ticker, {})

        changed = any(
            str(old.get(field, "")).strip()
            and str(latest.get(field, "")).strip()
            and str(old.get(field, "")).strip().casefold()
            != str(latest.get(field, "")).strip().casefold()
            for field in metadata_fields
        )

        seen_runs = set(history["run_id"])
        absent_streak = 0

        if ticker not in current_tickers:
            for run in reversed(run_order.to_dict(orient="records")):
                if run["run_id"] in seen_runs:
                    break

                if str(run["run_complete"]).casefold() in {"true", "1"}:
                    absent_streak += 1

        records.append(
            {
                "symbol": str(
                    latest.get("symbol", "")
                    or ticker.removesuffix(".NS")
                ),
                "company_name": str(latest.get("company_name", "")),
                "yahoo_ticker": ticker,
                "first_seen_utc": str(
                    history.iloc[0]["observed_at_utc"]
                ),
                "last_seen_utc": str(
                    history.iloc[-1]["observed_at_utc"]
                ),
                "runs_seen": int(history["run_id"].nunique()),
                "consecutive_runs_absent": absent_streak,
                "observed_in_latest_run": ticker in current_tickers,
                "yahoo_exchange": str(
                    latest.get("yahoo_exchange", "")
                ),
                "quote_type": str(latest.get("quote_type", "")),
                "currency": str(latest.get("currency", "")),
                "sector": str(latest.get("sector", "")),
                "industry": str(latest.get("industry", "")),
                "market_cap": str(latest.get("market_cap", "")),
                "metadata_change_flag": bool(changed),
                "candidate_status": (
                    "observed_latest_run"
                    if ticker in current_tickers
                    else "not_observed_latest_run"
                ),
            }
        )

    registry = pd.DataFrame(
        records,
        columns=REGISTRY_COLUMNS,
    )

    # Apply exactly the same textual dtypes used when replaying the CSV.
    registry = _normalise_registry_dtypes(registry)

    observations.to_csv(observations_path, index=False)
    registry.to_csv(registry_path, index=False)

    reported_total = supplied_summary.get("reported_total")
    raw_count = supplied_summary.get("raw_quote_count")

    diagnostics = {
        "run_id": effective_run_id,
        "observed_at_utc": timestamp,
        "input_rows": len(incoming),
        "valid_unique_candidates": len(valid),
        "malformed_or_non_ns_rows": len(malformed),
        "duplicate_ticker_rows": duplicate_count,
        "new_candidates_this_run": len(
            current_tickers - before_tickers
        ),
        "returning_candidates_this_run": int(
            sum(
                1
                for ticker in current_tickers & before_tickers
                if str(
                    prior_meta.get(ticker, {}).get(
                        "observed_in_latest_run", ""
                    )
                ).casefold()
                in {"false", "0"}
            )
        ),
        "not_observed_latest_run": (
            int(
                (~registry["observed_in_latest_run"].astype(bool)).sum()
            )
            if not registry.empty
            else 0
        ),
        "historical_candidate_count": (
            int(registry["yahoo_ticker"].nunique())
            if not registry.empty
            else 0
        ),
        "recorded_discovery_run_count": int(
            observations["run_id"].nunique()
        ),
        "reported_total": reported_total,
        "raw_quote_count": raw_count,
        "page_limit_reached": page_limit_reached,
        "run_complete": not page_limit_reached,
        "reported_total_exceeds_raw_quote_count": (
            int(reported_total) > int(raw_count)
            if reported_total is not None and raw_count is not None
            else None
        ),
        "coverage_claim": (
            "historical_yahoo_screener_candidate_inventory_"
            "not_complete_nse_universe"
        ),
        "absence_interpretation": (
            "incomplete_runs_excluded_from_absence_streaks; "
            "not_observed_in_latest_yahoo_screener_run_"
            "not_delisting_evidence"
        ),
        "observations_file": str(observations_path),
        "registry_file": str(registry_path),
        "prior_distinct_run_count": prior_run_count,
    }

    report_path.write_text(
        json.dumps(diagnostics, indent=2),
        encoding="utf-8",
    )

    state_path.write_text(
        json.dumps(
            {
                "input_fingerprint": fingerprint,
                "run_id": effective_run_id,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    return registry, diagnostics
