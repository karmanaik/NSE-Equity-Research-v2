"""Run a fully offline market-data ingestion and persistence acceptance test.

This script uses synthetic OHLCV rows and an injected fetcher. It never imports
or contacts yfinance, and it writes only inside a temporary acceptance workspace
unless --workdir is supplied.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from nse_equity_research.common.ingestion import IngestionConfig, run_market_data_ingestion


def _synthetic_frame(closes: list[float]) -> pd.DataFrame:
    dates = pd.to_datetime(["2026-12-09", "2026-12-10"][: len(closes)])
    return pd.DataFrame(
        {
            "Open": closes,
            "High": [value + 1 for value in closes],
            "Low": [value - 1 for value in closes],
            "Close": closes,
            "Adj Close": closes,
            "Volume": [1000, 1200][: len(closes)],
            "Dividends": [0.0] * len(closes),
            "Stock Splits": [0.0] * len(closes),
        },
        index=dates,
    )


def run_acceptance(workdir: str | Path | None = None) -> dict:
    """Exercise first load, incremental upsert, no-new-data and failure audit."""
    if workdir is None:
        root = Path(tempfile.mkdtemp(prefix="nse-ingestion-acceptance-"))
        cleanup = True
    else:
        root = Path(workdir).resolve()
        if root.exists() and any(root.iterdir()):
            raise FileExistsError(f"Acceptance workdir must be empty: {root}")
        root.mkdir(parents=True, exist_ok=True)
        cleanup = False

    historical = root / "historical" / "market"
    reports = root / "reports"
    database = root / "research.duckdb"
    cfg = IngestionConfig(max_attempts=1, request_pause_seconds=0, backoff_seconds=0)
    checks: dict[str, bool] = {}

    try:
        first = run_market_data_ingestion(
            ["TEST.NS"], historical, database, cfg,
            fetcher=lambda _ticker, _since: _synthetic_frame([100.0, 101.0]),
            sleeper=lambda _seconds: None, reports_dir=reports,
        )
        checks["initial_fetch_success"] = first["successful"] == 1 and first["rows_received"] == 2
        parquet_path = historical / "TEST.NS.parquet"
        checks["parquet_created_and_readable"] = parquet_path.is_file() and len(pd.read_parquet(parquet_path)) == 2

        seen_since: list[date | None] = []
        def revised_fetch(_ticker: str, since: date | None) -> pd.DataFrame:
            seen_since.append(since)
            return _synthetic_frame([100.0, 105.0])

        run_market_data_ingestion(
            ["TEST.NS"], historical, database, cfg, fetcher=revised_fetch,
            sleeper=lambda _seconds: None, reports_dir=reports,
        )
        checks["incremental_overlap_requested"] = bool(seen_since and seen_since[0] is not None)
        checks["incremental_upsert_no_duplicate_dates"] = len(pd.read_parquet(parquet_path)) == 2

        empty = run_market_data_ingestion(
            ["TEST.NS"], historical, database, cfg,
            fetcher=lambda _ticker, _since: pd.DataFrame(),
            sleeper=lambda _seconds: None, reports_dir=reports,
        )
        checks["empty_response_preserves_history"] = empty["no_new_data"] == 1 and len(pd.read_parquet(parquet_path)) == 2

        failed = run_market_data_ingestion(
            ["BROKEN.NS"], historical, database, cfg,
            fetcher=lambda _ticker, _since: (_ for _ in ()).throw(ConnectionError("synthetic offline failure")),
            sleeper=lambda _seconds: None, reports_dir=reports,
        )
        checks["ticker_failure_is_reported"] = failed["failed"] == 1

        with duckdb.connect(str(database), read_only=True) as con:
            bar_count = con.execute("SELECT COUNT(*) FROM daily_ohlcv WHERE yahoo_ticker = 'TEST.NS'").fetchone()[0]
            latest_close = con.execute(
                "SELECT close FROM daily_ohlcv WHERE yahoo_ticker = 'TEST.NS' AND trade_date = DATE '2026-12-10'"
            ).fetchone()[0]
            run_count = con.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
            failed_audit = con.execute(
                "SELECT status FROM pipeline_ticker_runs WHERE yahoo_ticker = 'BROKEN.NS' ORDER BY completed_at DESC LIMIT 1"
            ).fetchone()
        checks["duckdb_rows_persisted"] = bar_count == 2
        checks["duckdb_revision_upserted"] = latest_close == 105.0
        checks["run_level_audit_persisted"] = run_count == 4
        checks["ticker_failure_audit_persisted"] = failed_audit == ("failed",)
        checks["ingestion_reports_created"] = len(list(reports.glob("market_ingestion_*.json"))) >= 1

        result = {
            "acceptance_test": "offline_market_data_ingestion_and_persistence",
            "network_requests": 0,
            "provider": "synthetic_injected_fetcher",
            "workspace": str(root),
            "checks": checks,
            "passed": sum(checks.values()),
            "total": len(checks),
            "status": "PASS" if all(checks.values()) else "FAIL",
            "live_yahoo_acceptance": "NOT_PERFORMED",
            "active_universe_changed": False,
        }
        if result["status"] != "PASS":
            raise RuntimeError(json.dumps(result, indent=2))
        return result
    finally:
        if cleanup:
            shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Optional empty directory to retain acceptance artifacts")
    args = parser.parse_args()
    result = run_acceptance(args.workdir)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
