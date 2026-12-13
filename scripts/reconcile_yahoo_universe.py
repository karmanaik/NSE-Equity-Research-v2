from __future__ import annotations

import argparse
import json
from pathlib import Path

from nse_equity_research.common.config import resolve_project_path
from nse_equity_research.common.universe_ledger import reconcile_discovery_run

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reconcile a saved Yahoo screener discovery into the historical candidate ledger."
    )
    parser.add_argument("--discovery-csv", required=True, help="Saved Yahoo discovery CSV")
    parser.add_argument("--summary-json", help="Optional matching discovery summary JSON")
    parser.add_argument("--run-id", help="Stable run ID; reusing it replaces that run idempotently")
    parser.add_argument("--ledger-dir", default="data/persistence/yahoo_candidate_ledger")
    args = parser.parse_args()

    discovery_path = resolve_project_path(args.discovery_csv)
    ledger_dir = resolve_project_path(args.ledger_dir)
    summary = {}
    if args.summary_json:
        summary = json.loads(resolve_project_path(args.summary_json).read_text(encoding="utf-8"))
    _registry, report = reconcile_discovery_run(
        discovery_path, ledger_dir, run_id=args.run_id, summary=summary
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
