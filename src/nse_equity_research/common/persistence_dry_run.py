"""Create and verify a synthetic snapshot for a remote Git persistence dry run.

This command never contacts Yahoo Finance and never reads production research data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from nse_equity_research.common.snapshots import create_snapshot, restore_snapshot, verify_snapshot

FIXTURES = {
    "data/reports/dry_run_report.json": '{"ticker":"SYNTHETIC.NS","status":"TEST_ONLY","score":42}\n',
    "data/persistence/monthly_usage.json": json.dumps(
        {
            "schema_version": "1.0.0",
            "months": {
                "2099-01": {
                    "runs_started": 1,
                    "runs_completed": 1,
                    "runs_failed": 0,
                    "actual_minutes": 1.25,
                    "reserved_minutes": 0.0,
                    "snapshot_bytes_total": 1234,
                    "last_run": "2099-01-01-01",
                    "reservations": [],
                }
            },
            "test_only": True,
        },
        indent=2,
    ) + "\n",
    "dashboard/data/dashboard.json": '{"schema_version":"1.0.0","mode":"DRY_RUN_ONLY","technical":[],"fundamental":[]}\n',
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_fixture(output: str | Path) -> dict:
    output_path = Path(output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nse-persistence-dry-run-") as temp_dir:
        root = Path(temp_dir)
        for relative, content in FIXTURES.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        manifest = create_snapshot(root, output_path)
    verification = verify_snapshot(output_path)
    return {
        "status": "created",
        "test_only": True,
        "snapshot": str(output_path),
        "snapshot_sha256": _sha256(output_path),
        "file_count": verification["file_count"],
        "total_size_bytes": verification["total_size_bytes"],
        "manifest_file_count": manifest["file_count"],
    }


def recover_and_update(snapshot: str | Path, workspace: str | Path,
                        receipt: str | Path, run_id: str,
                        run_attempt: str | None = None) -> dict:
    archive = Path(snapshot).resolve()
    target = Path(workspace).resolve()
    if target.exists() and any(target.iterdir()):
        raise RuntimeError(
            f"Recovery workspace must be new or empty; refusing to overwrite existing files: {target}"
        )
    target.mkdir(parents=True, exist_ok=True)
    verification = restore_snapshot(archive, target)
    for relative, expected in FIXTURES.items():
        restored = target / relative
        if not restored.is_file() or restored.read_text(encoding="utf-8") != expected:
            raise RuntimeError(f"Recovered fixture does not match expected content: {relative}")

    receipt_path = Path(receipt).resolve()
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": "recovered_and_verified",
        "test_only": True,
        "run_id": run_id,
        "run_attempt": run_attempt,
        "snapshot_sha256": _sha256(archive),
        "restored_file_count": verification["file_count"],
        "restored_paths": sorted(FIXTURES),
        "monthly_ledger_preserved": True,
        "dashboard_payload_preserved": True,
    }
    receipt_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def verify_receipt(snapshot: str | Path, receipt: str | Path, run_id: str,
                   run_attempt: str | None = None) -> dict:
    archive = Path(snapshot).resolve()
    receipt_path = Path(receipt).resolve()
    if not receipt_path.is_file():
        raise FileNotFoundError(f"Recovery receipt is missing: {receipt_path}")
    payload = json.loads(receipt_path.read_text(encoding="utf-8"))
    if payload.get("status") != "recovered_and_verified" or payload.get("test_only") is not True:
        raise RuntimeError("Recovery receipt has an unexpected status or scope")
    if payload.get("run_id") != run_id:
        raise RuntimeError("Recovery receipt run ID does not match this workflow run")
    if run_attempt is not None and payload.get("run_attempt") != run_attempt:
        raise RuntimeError("Recovery receipt run attempt does not match this workflow attempt")
    if payload.get("snapshot_sha256") != _sha256(archive):
        raise RuntimeError("Snapshot checksum changed between publish and recovery")
    if sorted(payload.get("restored_paths", [])) != sorted(FIXTURES):
        raise RuntimeError("Recovery receipt does not list the complete fixture set")
    if payload.get("restored_file_count") != len(FIXTURES):
        raise RuntimeError("Recovery receipt file count does not match the synthetic fixture set")
    return {
        "status": "fresh_runner_recovery_verified",
        "test_only": True,
        "run_id": run_id,
        "restored_file_count": payload["restored_file_count"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--output", required=True)
    recover = sub.add_parser("recover")
    recover.add_argument("--snapshot", required=True)
    recover.add_argument("--workspace", required=True)
    recover.add_argument("--receipt", required=True)
    recover.add_argument("--run-id", required=True)
    recover.add_argument("--run-attempt")
    verify = sub.add_parser("verify-receipt")
    verify.add_argument("--snapshot", required=True)
    verify.add_argument("--receipt", required=True)
    verify.add_argument("--run-id", required=True)
    verify.add_argument("--run-attempt")
    args = parser.parse_args()

    if args.command == "create":
        result = create_fixture(args.output)
    elif args.command == "recover":
        result = recover_and_update(
            args.snapshot, args.workspace, args.receipt, args.run_id, args.run_attempt
        )
    else:
        result = verify_receipt(args.snapshot, args.receipt, args.run_id, args.run_attempt)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
