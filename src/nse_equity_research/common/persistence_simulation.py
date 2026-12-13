"""Exercise persistence across three isolated, ephemeral runner workspaces.

This is a local acceptance simulation. It does not contact GitHub or Yahoo Finance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from nse_equity_research.common.snapshots import create_snapshot, restore_snapshot, verify_snapshot


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_state(root: Path, relative: str, content: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run_simulation(workdir: str | Path | None = None) -> dict:
    """Create state on runner A, restore/update on B, then recover on C."""
    manager = tempfile.TemporaryDirectory(prefix="nse-persistence-") if workdir is None else None
    base = Path(manager.name if manager else workdir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    runner_a, runner_b, runner_c = (base / name for name in ("runner-a", "runner-b", "runner-c"))
    for runner in (runner_a, runner_b, runner_c):
        runner.mkdir(parents=True, exist_ok=True)

    # Runner A: initial state, including the monthly budget ledger.
    write_state(runner_a, "data/raw/market.csv", "ticker,date,close\nABC.NS,2026-12-01,100\n")
    write_state(runner_a, "data/processed/clean.parquet.placeholder", "processed-state-v1")
    write_state(runner_a, "data/historical/fundamentals.json", '{"ABC.NS":{"revenue":1000}}')
    write_state(runner_a, "data/reports/technical.csv", "ticker,score\nABC.NS,75\n")
    write_state(runner_a, "data/persistence/monthly_usage.json", json.dumps({
        "schema_version": "1.0.0",
        "months": {"2026-12": {"runs_started": 1, "runs_completed": 1,
                                  "runs_failed": 0, "actual_minutes": 4.2,
                                  "reserved_minutes": 0, "reservations": []}},
    }, sort_keys=True))
    write_state(runner_a, "dashboard/data/dashboard.json", '{"schema_version":"1.0.0","technical":[]}')

    snapshot_a = base / "runner-a-state.zip"
    manifest_a = create_snapshot(runner_a, snapshot_a)
    verified_a = verify_snapshot(snapshot_a)

    # Runner B is a fresh workspace: prove it has no inherited state before restore.
    if any(runner_b.iterdir()):
        raise AssertionError("Runner B was not empty before restoration")
    restored_b = restore_snapshot(snapshot_a, runner_b)
    expected_paths = {item["path"] for item in manifest_a["files"]}
    actual_paths = {p.relative_to(runner_b).as_posix() for p in runner_b.rglob("*") if p.is_file()}
    if actual_paths != expected_paths:
        raise AssertionError(f"Runner B restored file set differs: {actual_paths ^ expected_paths}")

    # Simulate a second run updating the data and monthly usage ledger.
    write_state(runner_b, "data/raw/market.csv",
                "ticker,date,close\nABC.NS,2026-12-01,100\nABC.NS,2026-12-08,105\n")
    ledger_path = runner_b / "data/persistence/monthly_usage.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    month = ledger["months"]["2026-12"]
    month["runs_started"] = 2
    month["runs_completed"] = 2
    month["actual_minutes"] = 9.1
    ledger_path.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    snapshot_b = base / "runner-b-state.zip"
    manifest_b = create_snapshot(runner_b, snapshot_b)
    verified_b = verify_snapshot(snapshot_b)

    # Runner C is another isolated workspace; restore and check continuity.
    restore_c = restore_snapshot(snapshot_b, runner_c)
    restored_ledger = json.loads((runner_c / "data/persistence/monthly_usage.json").read_text())
    restored_market = (runner_c / "data/raw/market.csv").read_text(encoding="utf-8")
    if restored_ledger["months"]["2026-12"]["runs_started"] != 2:
        raise AssertionError("Monthly usage ledger did not survive the second runner")
    if "2026-12-08,105" not in restored_market:
        raise AssertionError("Updated market data did not survive the second runner")

    # Compare every file in the final workspace to the second snapshot manifest.
    final_hashes = {p.relative_to(runner_c).as_posix(): digest(p)
                    for p in runner_c.rglob("*") if p.is_file()}
    expected_hashes = {item["path"]: item["sha256"] for item in manifest_b["files"]}
    if final_hashes != expected_hashes:
        raise AssertionError("Final restored workspace does not match the published snapshot")

    result = {
        "simulation": "passed",
        "runner_workspaces": 3,
        "runner_a_files": manifest_a["file_count"],
        "runner_b_files": manifest_b["file_count"],
        "runner_a_snapshot_bytes": snapshot_a.stat().st_size,
        "runner_b_snapshot_bytes": snapshot_b.stat().st_size,
        "runner_a_verification": verified_a["valid"],
        "runner_b_verification": verified_b["valid"],
        "runner_b_restored_files": len(restored_b["restored_files"]),
        "runner_c_restored_files": len(restore_c["restored_files"]),
        "monthly_ledger_runs_after_restore": restored_ledger["months"]["2026-12"]["runs_started"],
        "market_data_update_survived": True,
        "all_final_file_checksums_match": True,
        "external_services_used": False,
    }
    if manager:
        manager.cleanup()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", help="Optional directory to retain simulation workspaces")
    args = parser.parse_args()
    print(json.dumps(run_simulation(args.workdir), indent=2))


if __name__ == "__main__":
    main()
