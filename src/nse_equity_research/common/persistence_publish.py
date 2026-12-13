"""Prepare a safe rolling persistence-branch publication.

Successful runs publish the full refreshed state. Failed runs publish only the
updated monthly usage ledger while retaining the last known-good research data.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

DATA_DIRS = ("raw", "processed", "historical", "reports", "database", "persistence")
LEDGER_RELATIVE = Path("data/persistence/monthly_usage.json")
DASHBOARD_RELATIVE = Path("dashboard-data.json")


def _copy_tree_contents(source: Path, destination: Path) -> None:
    if not source.is_dir():
        return
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        elif item.is_file():
            shutil.copy2(item, target)


def prepare_publication(source_root: str | Path, previous_root: str | Path,
                        output_root: str | Path, success: bool) -> dict:
    """Stage state for publishing without replacing good data after failures."""
    source = Path(source_root).resolve()
    previous = Path(previous_root).resolve()
    output = Path(output_root).resolve()
    if output == source or output == previous:
        raise ValueError("Publication output must be separate from source and previous state")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    copied: list[str] = []
    if success:
        for name in DATA_DIRS:
            src = source / "data" / name
            dst = output / "data" / name
            _copy_tree_contents(src, dst)
            if dst.exists():
                copied.append(f"data/{name}")
        dashboard = source / "dashboard/data/dashboard.json"
        if dashboard.is_file():
            target = output / DASHBOARD_RELATIVE
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dashboard, target)
            copied.append(str(DASHBOARD_RELATIVE))
        mode = "full_state"
    else:
        # Keep the last known-good data and dashboard; only advance the ledger.
        for name in DATA_DIRS:
            src = previous / "data" / name
            dst = output / "data" / name
            _copy_tree_contents(src, dst)
            if dst.exists():
                copied.append(f"data/{name}")
        dashboard = previous / DASHBOARD_RELATIVE
        if dashboard.is_file():
            shutil.copy2(dashboard, output / DASHBOARD_RELATIVE)
            copied.append(str(DASHBOARD_RELATIVE))
        current_ledger = source / LEDGER_RELATIVE
        if current_ledger.is_file():
            target = output / LEDGER_RELATIVE
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(current_ledger, target)
            if str(LEDGER_RELATIVE) not in copied:
                copied.append(str(LEDGER_RELATIVE))
        mode = "ledger_only_preserve_last_good_state"

    return {"mode": mode, "success": bool(success), "output": str(output),
            "copied_paths": sorted(set(copied)),
            "ledger_present": (output / LEDGER_RELATIVE).is_file(),
            "dashboard_present": (output / DASHBOARD_RELATIVE).is_file()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Current workflow workspace")
    parser.add_argument("--previous", required=True, help="Restored previous persistence workspace")
    parser.add_argument("--output", required=True, help="Clean staging directory")
    parser.add_argument("--success", choices=("true", "false"), required=True)
    args = parser.parse_args()
    result = prepare_publication(args.source, args.previous, args.output, args.success == "true")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
