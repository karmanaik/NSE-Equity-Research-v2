from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import yaml

from nse_equity_research.common.usage_budget import (
    DEFAULT_LIMITS,
    finish_run,
    monthly_report,
    preflight,
)

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "data/persistence/monthly_usage.json"
LIMITS = {**DEFAULT_LIMITS, **yaml.safe_load((ROOT / "config/usage_budget.yaml").read_text(encoding="utf-8"))}


def main() -> None:
    parser = argparse.ArgumentParser(description="Enforce and report monthly pipeline usage budgets")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("preflight")
    check.add_argument("--persistence-size-bytes", type=int, default=0)
    done = sub.add_parser("finish")
    done.add_argument("--run-id", required=True)
    done.add_argument("--started-epoch", type=float, required=True)
    done.add_argument("--success", choices=["true", "false"], default="true")
    done.add_argument("--snapshot", default="data/snapshots/research-state.zip")
    report = sub.add_parser("report")
    report.add_argument("--month")
    args = parser.parse_args()
    if args.command == "preflight":
        result = preflight(LEDGER, LIMITS, args.persistence_size_bytes)
    elif args.command == "finish":
        snapshot = ROOT / args.snapshot
        size = snapshot.stat().st_size if snapshot.exists() else 0
        result = finish_run(LEDGER, args.run_id, (time.time() - args.started_epoch) / 60,
                            size, args.success == "true", LIMITS)
    else:
        result = monthly_report(LEDGER, args.month, LIMITS)
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
