from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

from nse_equity_research.common.candidate_batch import build_candidate_verification_plan
from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_candidate_universe
from nse_equity_research.common.universe_registry import build_verification_queue, load_registry
from nse_equity_research.common.usage_budget import (
    DEFAULT_LIMITS,
    directory_size_bytes,
    monthly_report,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare a non-mutating, budget-aware candidate-verification plan; makes no Yahoo requests."
    )
    parser.add_argument("--batch-size", type=int, default=5)
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "config/universe_verification.yaml").read_text(encoding="utf-8")) or {}
    max_batch = int(cfg.get("max_batch_size", 100))
    if not 1 <= args.batch_size <= max_batch:
        parser.error(f"--batch-size must be between 1 and {max_batch}")

    settings = load_settings()
    candidates_path = resolve_project_path(settings["universe"].get("candidate_file", "config/yahoo_ticker_candidates.csv"))
    registry_path = resolve_project_path("data/persistence/universe_verification_registry.csv")
    candidates = load_candidate_universe(candidates_path)
    registry = load_registry(registry_path)
    queue = build_verification_queue(
        candidates, registry, batch_size=args.batch_size,
        history_refresh_days=int(cfg.get("candidate_history_refresh_days", 7)),
    )

    budget_cfg = yaml.safe_load((ROOT / "config/usage_budget.yaml").read_text(encoding="utf-8")) or {}
    limits = {**DEFAULT_LIMITS, **budget_cfg}
    ledger_path = resolve_project_path("data/persistence/monthly_usage.json")
    usage = monthly_report(ledger_path, limits=limits)
    persistence_bytes = directory_size_bytes(["data/persistence"], root=ROOT)
    plan = build_candidate_verification_plan(queue, usage, limits, persistence_bytes)
    plan["generated_at_utc"] = datetime.now(UTC).isoformat()
    plan["candidate_source"] = str(candidates_path.relative_to(ROOT))
    plan["registry_source"] = str(registry_path.relative_to(ROOT))
    plan["monthly_ledger_source"] = str(ledger_path.relative_to(ROOT))

    report_dir = resolve_project_path(settings["data"]["reports_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)
    output = report_dir / "candidate_verification_plan_latest.json"
    output.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(json.dumps(plan, indent=2))
    print(f"Plan saved: {output}")


if __name__ == "__main__":
    main()
