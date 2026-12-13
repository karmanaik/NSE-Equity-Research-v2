"""Audit the limits of historical universe and issuer-identity evidence."""
import argparse
import json
from datetime import UTC, datetime

from nse_equity_research.common.config import resolve_project_path
from nse_equity_research.common.research_scope import (
    assess_point_in_time_scope,
    audit_identity_crosswalk,
    audit_membership_snapshots,
    load_csv_if_exists,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="Research period start YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="Research period end YYYY-MM-DD")
    parser.add_argument("--snapshots", default="data/persistence/universe_membership_snapshots.csv")
    parser.add_argument("--crosswalk", default="config/security_identity_crosswalk.csv")
    parser.add_argument("--output", default="data/reports/point_in_time_scope_latest.json")
    args = parser.parse_args()
    snapshots = load_csv_if_exists(resolve_project_path(args.snapshots))
    crosswalk = load_csv_if_exists(resolve_project_path(args.crosswalk))
    result = assess_point_in_time_scope(args.start, args.end, snapshots, crosswalk)
    result["generated_at_utc"] = datetime.now(UTC).isoformat()
    result["snapshot_ledger_audit"] = audit_membership_snapshots(snapshots)
    result["issuer_identity_crosswalk_audit"] = audit_identity_crosswalk(crosswalk)
    output = resolve_project_path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"status": result["status"], "point_in_time_controlled": False,
                      "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
