"""Run the offline market-data ingestion and persistence acceptance test."""
from __future__ import annotations

import argparse
import json

from nse_equity_research.common.ingestion_acceptance import run_acceptance


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Optional empty directory to retain acceptance artifacts")
    args = parser.parse_args()
    result = run_acceptance(args.workdir)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
