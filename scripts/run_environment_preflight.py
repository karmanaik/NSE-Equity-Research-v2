from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nse_equity_research.common.environment_preflight import build_environment_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run offline environment checks before monthly budget reservation.")
    parser.add_argument("--mode", choices=["candidate_verification", "research_pipeline"], default="candidate_verification")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    report = build_environment_report(ROOT, args.mode)
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        path = Path(args.output)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["status"] == "ready" else 2


if __name__ == "__main__":
    raise SystemExit(main())
