from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from nse_equity_research.common.config import resolve_project_path
from nse_equity_research.common.universe_promotion import (
    ACTIVE_COLUMNS,
    build_promotion_review,
    load_history_coverage,
    load_manual_reviews,
    prepare_manual_review_template,
    promote_approved_tickers,
)
from nse_equity_research.common.universe_registry import load_registry, load_sector_mapping

ROOT = Path(__file__).resolve().parents[1]


def latest_coverage_file() -> Path | None:
    processed = resolve_project_path("data/processed")
    files = sorted(processed.glob("universe_history_coverage_*.csv"), key=lambda path: path.stat().st_mtime)
    return files[-1] if files else None


def atomic_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temp, index=False)
    temp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit candidate eligibility and explicitly promote approved Yahoo tickers."
    )
    parser.add_argument("--prepare-review", action="store_true", help="Add blank human-review rows without overwriting existing decisions.")
    parser.add_argument("--promote", action="store_true", help="Promote explicitly selected eligible tickers.")
    parser.add_argument("--tickers", nargs="+", default=[], help="Exact Yahoo tickers, e.g. RELIANCE.NS TCS.NS")
    parser.add_argument("--approved-by", default="", help="Reviewer/operator approving the promotion")
    parser.add_argument("--approval-notes", default="", help="Reason for the promotion approval")
    parser.add_argument("--confirm", default="", help="Must exactly match the configured confirmation phrase")
    parser.add_argument("--history-file", default="", help="Optional explicit historical coverage CSV")
    args = parser.parse_args()

    cfg_path = resolve_project_path("config/universe_promotion.yaml")
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    registry_path = resolve_project_path(cfg.get("registry_file", "data/persistence/universe_verification_registry.csv"))
    reviews_path = resolve_project_path(cfg.get("manual_review_file", "config/universe_manual_reviews.csv"))
    active_path = resolve_project_path(cfg.get("active_universe_file", "config/universe_active.csv"))
    mapping_path = resolve_project_path(cfg.get("sector_mapping_file", "config/sector_mapping.yaml"))
    history_path = Path(args.history_file) if args.history_file else latest_coverage_file()
    if history_path is not None and not history_path.is_absolute():
        history_path = resolve_project_path(str(history_path))

    registry = load_registry(registry_path)
    if args.prepare_review:
        existing_reviews = load_manual_reviews(reviews_path)
        prepared = prepare_manual_review_template(registry, existing_reviews)
        atomic_csv(prepared, reviews_path)
        review_artifact = resolve_project_path("data/reports/universe_manual_review_template_latest.csv")
        atomic_csv(prepared, review_artifact)
        print(json.dumps({
            "status": "manual_review_template_prepared",
            "review_file": str(reviews_path),
            "persisted_review_artifact": str(review_artifact),
            "registry_candidates": len(registry),
            "review_rows": len(prepared),
            "instruction": "Complete all review columns manually; do not mark approvals without reviewing the candidate.",
        }, indent=2))
        return

    history = load_history_coverage(history_path)
    reviews = load_manual_reviews(reviews_path)
    report = build_promotion_review(
        registry,
        history,
        load_sector_mapping(mapping_path),
        reviews,
        minimum_history_rows=int(cfg.get("minimum_history_rows", 200)),
        stale_after_days=int(cfg.get("stale_history_after_days", 7)),
    )
    reports_dir = resolve_project_path("data/reports")
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / "universe_promotion_review_latest.csv"
    atomic_csv(report, report_path)
    summary = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "registry_count": len(registry),
        "history_coverage_file": str(history_path) if history_path and history_path.exists() else None,
        "manual_review_file": str(reviews_path),
        "eligible_count": int(report["eligible"].sum()) if not report.empty else 0,
        "blocked_count": int((~report["eligible"]).sum()) if not report.empty else 0,
        "review_report": str(report_path),
        "active_universe_file": str(active_path),
        "coverage_claim": "Yahoo candidate eligibility only; not certification of complete or current NSE listing status",
    }

    if args.promote:
        phrase = str(cfg.get("confirmation_phrase", "PROMOTE VERIFIED YAHOO TICKERS"))
        if args.confirm != phrase:
            parser.error(f"Remote/local promotion requires --confirm '{phrase}'")
        if not args.tickers:
            parser.error("--promote requires --tickers with exact Yahoo symbols")
        if not args.approved_by.strip() or not args.approval_notes.strip():
            parser.error("--promote requires --approved-by and --approval-notes")
        if active_path.exists():
            active = pd.read_csv(active_path, dtype=str).fillna("")
        else:
            active = pd.DataFrame(columns=ACTIVE_COLUMNS)
        promoted = promote_approved_tickers(
            report, active, args.tickers,
            approved_by=args.approved_by,
            approval_notes=args.approval_notes,
        )
        atomic_csv(promoted, active_path)
        summary.update({
            "status": "promotion_completed",
            "promoted_tickers": [ticker.upper() for ticker in args.tickers],
            "active_universe_count": len(promoted),
            "active_universe_file": str(active_path),
        })
    else:
        summary["status"] = "promotion_audit_only"
        summary["next_action"] = "Complete manual review, inspect the promotion report, then explicitly promote selected eligible tickers."

    summary_path = reports_dir / "universe_promotion_summary_latest.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
