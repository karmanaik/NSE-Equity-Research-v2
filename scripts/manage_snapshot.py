from __future__ import annotations

import argparse
import json
from pathlib import Path

from nse_equity_research.common.snapshots import create_snapshot, restore_snapshot, verify_snapshot

ROOT = Path(__file__).resolve().parents[1]

def main() -> None:
    parser = argparse.ArgumentParser(description="Create, verify or restore a portable project-state snapshot")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--output", default="data/snapshots/research-state.zip")
    verify = sub.add_parser("verify")
    verify.add_argument("archive")
    restore = sub.add_parser("restore")
    restore.add_argument("archive")
    args = parser.parse_args()
    if args.command == "create":
        result = create_snapshot(ROOT, ROOT / args.output)
    elif args.command == "verify":
        result = verify_snapshot(ROOT / args.archive)
    else:
        result = restore_snapshot(ROOT / args.archive, ROOT)
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
