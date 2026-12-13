"""Run a local three-runner persistence and recovery acceptance simulation."""
from __future__ import annotations

import argparse
import json

from nse_equity_research.common.persistence_simulation import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Optional directory to retain simulation workspaces")
    args = parser.parse_args()
    print(json.dumps(run_simulation(args.workdir), indent=2))


if __name__ == "__main__":
    main()
