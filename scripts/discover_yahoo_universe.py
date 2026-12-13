from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe_discovery import (
    discover_yahoo_nse_candidates,
    merge_candidate_file,
)
from nse_equity_research.common.usage_budget import (
    DEFAULT_LIMITS,
    directory_size_bytes,
    finish_run,
    preflight,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Discover a bounded set of Yahoo Finance India equity candidates."
    )
    parser.add_argument("--max-pages", type=int, default=2, help="Maximum Yahoo screener pages (1-8).")
    parser.add_argument("--page-size", type=int, default=250, help="Results per page (1-250).")
    parser.add_argument("--pause-seconds", type=float, default=1.0)
    parser.add_argument("--promote", action="store_true", help="Append new candidates to the configured candidate CSV.")
    parser.add_argument("--output-dir", default="data/processed")
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 8:
        parser.error("--max-pages must be between 1 and 8")
    if not 1 <= args.page_size <= 250:
        parser.error("--page-size must be between 1 and 250")
    if not 0 <= args.pause_seconds <= 10:
        parser.error("--pause-seconds must be between 0 and 10")

    settings = load_settings()
    budget_cfg = yaml.safe_load((ROOT / "config/usage_budget.yaml").read_text(encoding="utf-8")) or {}
    limits = {**DEFAULT_LIMITS, **budget_cfg}
    ledger_path = resolve_project_path("data/persistence/monthly_usage.json")
    persistence_bytes = directory_size_bytes(["data/persistence"], root=ROOT)
    reservation = preflight(ledger_path, limits, persistence_size_bytes=persistence_bytes)
    started = time.monotonic()
    success = False
    snapshot_bytes = 0
    try:
        discovered, summary = discover_yahoo_nse_candidates(
            max_pages=args.max_pages,
            page_size=args.page_size,
            pause_seconds=args.pause_seconds,
        )
        if discovered.empty:
            raise RuntimeError("Yahoo screener returned no eligible .NS equity candidates.")

        output_dir = resolve_project_path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        csv_path = output_dir / f"yahoo_screener_discovery_{stamp}.csv"
        json_path = output_dir / f"yahoo_screener_discovery_{stamp}.json"
        discovered.to_csv(csv_path, index=False)
        summary.update({"candidate_csv": str(csv_path), "promoted": False})
        if args.promote:
            candidate_path = resolve_project_path(
                settings["universe"].get("candidate_file", "config/yahoo_ticker_candidates.csv")
            )
            summary["promotion"] = merge_candidate_file(candidate_path, discovered)
            summary["promoted"] = True
        summary["monthly_budget_run_id"] = reservation["run_id"]
        json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
        success = True
    finally:
        elapsed_minutes = (time.monotonic() - started) / 60
        finish_run(
            ledger_path,
            reservation["run_id"],
            actual_minutes=elapsed_minutes,
            snapshot_bytes=snapshot_bytes,
            success=success,
            limits=limits,
        )


if __name__ == "__main__":
    main()
