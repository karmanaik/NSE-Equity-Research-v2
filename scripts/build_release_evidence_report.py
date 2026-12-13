"""Build a consolidated, offline release acceptance evidence report."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nse_equity_research.release.readiness import audit_release_readiness


def main() -> int:
    audit = audit_release_readiness(ROOT)
    manifest = json.loads((ROOT / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    validation = manifest.get("validation", {})
    report = {
        "report_type": "consolidated_release_acceptance_evidence",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "build": manifest.get("build"),
        "package_version": manifest.get("package_version"),
        "network_requests": 0,
        "usage_budget_reserved": False,
        "completed": {
            "ruff": validation.get("build53_user_reported_ruff"),
            "automated_tests": validation.get("build53_user_reported_full_suite"),
            "offline_ingestion_acceptance": validation.get("build53_user_reported_offline_acceptance"),
            "github_actions_persistence": validation.get("github_actions_persistence_integration"),
        },
        "not_performed_or_not_proven": {
            "live_yahoo_acceptance": validation.get("live_yahoo_acceptance", "NOT PERFORMED"),
            "active_universe_activation": validation.get("active_universe_activation", "NOT PERFORMED"),
            "historical_strategy_and_point_in_time_validation": validation.get(
                "historical_strategy_and_point_in_time_validation", "NOT PROVEN"
            ),
        },
        "readiness_audit": audit,
        "overall_release_acceptance": "BLOCKED" if audit["acceptance_status"] == "BLOCKED" else "READY",
    }
    output = ROOT / "data/reports/release_acceptance_evidence_latest.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if audit["static_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
