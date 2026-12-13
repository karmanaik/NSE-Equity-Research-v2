from __future__ import annotations

import argparse
import importlib.util
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from nse_equity_research.common.candidate_history import ingest_candidate_history
from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_candidate_universe, verify_yahoo_ticker
from nse_equity_research.common.universe_registry import (
    build_verification_queue,
    load_registry,
    record_candidate_history,
    record_verification,
    save_registry,
)
from nse_equity_research.common.usage_budget import (
    DEFAULT_LIMITS,
    directory_size_bytes,
    finish_run,
    preflight,
)

ROOT = Path(__file__).resolve().parents[1]


def release_dependency_blocked_candidates(registry):
    """Make candidates retryable when the prior failure was a local missing package."""
    frame = registry.copy()
    if frame.empty or "last_message" not in frame.columns:
        return frame
    dependency_failure = frame["last_message"].astype(str).str.contains(
        r"No module named ['\"]yfinance['\"]", regex=True, na=False
    )
    if dependency_failure.any():
        # The prior error happened before any provider request; it is not a Yahoo failure.
        from datetime import datetime
        frame.loc[dependency_failure, "next_check_at_utc"] = datetime.now(UTC).isoformat()
        frame.loc[dependency_failure, "failure_streak"] = "0"
    return frame


def require_yfinance() -> None:
    """Fail before reserving monthly budget if the provider client is unavailable."""
    if importlib.util.find_spec("yfinance") is None:
        raise RuntimeError(
            "Missing dependency: yfinance. Install project dependencies with "
            "'python -m pip install -r requirements.txt' before starting a budgeted run. "
            "No monthly run has been reserved."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a bounded due batch from the Yahoo NSE candidate queue.")
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Show due tickers without calling Yahoo or consuming budget.")
    parser.add_argument(
        "--budget-already-reserved", action="store_true",
        help="Internal workflow mode: reuse the parent pipeline reservation; requires GitHub Actions environment flags.",
    )
    args = parser.parse_args()

    settings = load_settings()
    cfg = yaml.safe_load((ROOT / "config/universe_verification.yaml").read_text(encoding="utf-8")) or {}
    batch_size = int(args.batch_size or cfg.get("batch_size", 20))
    if not 1 <= batch_size <= int(cfg.get("max_batch_size", 100)):
        parser.error(f"--batch-size must be between 1 and {cfg.get('max_batch_size', 100)}")
    candidates_path = resolve_project_path(settings["universe"].get("candidate_file", "config/yahoo_ticker_candidates.csv"))
    registry_path = resolve_project_path("data/persistence/universe_verification_registry.csv")
    candidates = load_candidate_universe(candidates_path)
    registry = release_dependency_blocked_candidates(load_registry(registry_path))
    queue = build_verification_queue(
        candidates, registry, batch_size=batch_size,
        history_refresh_days=int(cfg.get("candidate_history_refresh_days", 7)),
    )
    if args.dry_run:
        print(queue.to_json(orient="records", indent=2))
        return
    if not queue.empty:
        try:
            require_yfinance()
        except RuntimeError as exc:
            parser.error(str(exc))
    if queue.empty:
        print(json.dumps({"status": "no_due_candidates", "candidate_count": len(candidates), "registry_count": len(registry)}, indent=2))
        return

    budget_cfg = yaml.safe_load((ROOT / "config/usage_budget.yaml").read_text(encoding="utf-8")) or {}
    limits = {**DEFAULT_LIMITS, **budget_cfg}
    ledger_path = resolve_project_path("data/persistence/monthly_usage.json")
    if args.budget_already_reserved:
        if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("NSE_RESEARCH_BUDGET_RESERVED") != "true":
            parser.error("--budget-already-reserved is restricted to the parent GitHub Actions workflow")
        reservation = {"run_id": os.environ.get("GITHUB_RUN_ID", "parent-workflow-reservation")}
        owns_reservation = False
    else:
        persistence_bytes = directory_size_bytes(["data/persistence"], root=ROOT)
        reservation = preflight(ledger_path, limits, persistence_size_bytes=persistence_bytes)
        owns_reservation = True
    started = time.monotonic()
    success = False
    try:
        current = registry
        outcomes = []
        for candidate in queue.to_dict(orient="records"):
            identity_verification_performed = bool(candidate.get("identity_verification_due", True))
            if identity_verification_performed:
                try:
                    result = verify_yahoo_ticker(candidate["yahoo_ticker"])
                except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
                    result = {
                        "yahoo_ticker": candidate["yahoo_ticker"],
                        "verification_status": "error",
                        "history_status": "error",
                        "metadata_status": "error",
                        "verification_message": str(exc)[:500],
                    }
                current = record_verification(
                    current,
                    candidate,
                    result,
                    refresh_days=cfg.get("refresh_days", {}),
                )
            else:
                result = {"verification_status": candidate.get("previous_status", "unverified")}
            history_capture = None
            if result.get("verification_status") == "yahoo_equity_verified":
                try:
                    history_capture = ingest_candidate_history(
                        candidate["yahoo_ticker"],
                        resolve_project_path("data/historical/market"),
                        period=str(cfg.get("candidate_history_period", "2y")),
                    )
                    current = record_candidate_history(
                        current, candidate["yahoo_ticker"], history_capture
                    )
                except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
                    history_capture = {
                        "ticker": candidate["yahoo_ticker"],
                        "status": "error",
                        "error": str(exc)[:500],
                    }
                    current = record_candidate_history(
                        current, candidate["yahoo_ticker"], history_capture
                    )
            outcomes.append({
                "yahoo_ticker": candidate["yahoo_ticker"],
                "verification_status": result.get("verification_status", "error"),
                "identity_verification_performed": identity_verification_performed,
                "candidate_history_capture": history_capture,
            })
            time.sleep(float(cfg.get("pause_seconds", 1.0)))
        save_registry(current, registry_path)
        # Provider/network failures must close the reservation as failed, not successful.
        success = all(
            item["verification_status"] != "error"
            and (item.get("candidate_history_capture") or {}).get("status") != "error"
            for item in outcomes
        )
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        report_dir = resolve_project_path(settings["data"]["reports_dir"])
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"universe_verification_queue_{stamp}.json"
        summary = {
            "run_timestamp_utc": datetime.now(UTC).isoformat(),
            "provider": "Yahoo Finance via yfinance",
            "monthly_budget_run_id": reservation["run_id"],
            "budget_reservation_owner": "this_script" if owns_reservation else "parent_workflow",
            "batch_size_requested": batch_size,
            "checked_count": len(outcomes),
            "outcomes": outcomes,
            "registry_path": str(registry_path),
            "registry_count": len(current),
            "next_action": "Run another bounded batch in a later monthly-budget-approved execution.",
            "coverage_claim": "candidate_registry_only_not_complete_nse_universe",
        }
        report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
    finally:
        if owns_reservation:
            finish_run(
                ledger_path,
                reservation["run_id"],
                actual_minutes=(time.monotonic() - started) / 60,
                snapshot_bytes=0,
                success=success,
                limits=limits,
            )


if __name__ == "__main__":
    main()
