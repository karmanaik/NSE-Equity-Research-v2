from __future__ import annotations

import argparse
import json
from pathlib import Path

from nse_equity_research.common.config import resolve_project_path
from nse_equity_research.common.universe_ledger import reconcile_discovery_run


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Reconcile a saved Yahoo screener discovery "
            "into the historical candidate ledger."
        )
    )
    parser.add_argument(
        "--discovery-csv",
        required=True,
        help="Saved Yahoo discovery CSV",
    )
    parser.add_argument(
        "--summary-json",
        help="Optional matching discovery summary JSON",
    )
    parser.add_argument(
        "--run-id",
        help="Stable run ID; an existing ID can only replay identical input",
    )
    parser.add_argument(
        "--ledger-dir",
        default="data/persistence/yahoo_candidate_ledger",
    )
    args = parser.parse_args()

    discovery_path = resolve_project_path(args.discovery_csv)
    ledger_dir = resolve_project_path(args.ledger_dir)

    summary: dict = {}
    if args.summary_json:
        summary_path = resolve_project_path(args.summary_json)
        summary = json.loads(summary_path.read_text(encoding="utf-8"))

        if not isinstance(summary, dict):
            parser.error("--summary-json must contain a JSON object")

        summary_run_id = summary.get("run_id")
        if (
            args.run_id
            and summary_run_id
            and str(summary_run_id) != args.run_id
        ):
            parser.error("Summary run_id does not match --run-id")

        summary_source = (
            summary.get("discovery_csv") or summary.get("source_file")
        )
        if (
            summary_source
            and Path(str(summary_source)).name != discovery_path.name
        ):
            parser.error(
                "Summary discovery_csv/source_file does not match "
                "--discovery-csv"
            )

    # Prefer an explicitly supplied run ID; otherwise reuse the summary ID.
    effective_run_id = args.run_id or summary.get("run_id")

    _registry, report = reconcile_discovery_run(
        discovery_path,
        ledger_dir,
        run_id=effective_run_id,
        summary=summary,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
