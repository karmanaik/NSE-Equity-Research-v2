"""Run the offline project release-readiness audit."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nse_equity_research.release.readiness import audit_release_readiness


def main() -> int:
    result = audit_release_readiness(ROOT)
    output = ROOT / "data/reports/release_readiness_latest.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["static_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
