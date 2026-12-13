"""Exercise rolling data-branch persistence using a local bare Git remote.

This validates Git fetch/clone/commit/push mechanics locally, not GitHub token
permissions, Actions concurrency, or remote hosting behaviour.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from nse_equity_research.common.persistence_publish import prepare_publication


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, text=True,
                           capture_output=True, check=True)
    return result.stdout.strip()


def _write(root: Path, relative: str, content: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _publish(staging: Path, remote: Path, message: str) -> None:
    repo = staging
    _git(repo, "init", "-b", "data")
    _git(repo, "config", "user.name", "Persistence Simulation")
    _git(repo, "config", "user.email", "simulation@example.invalid")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)
    _git(repo, "push", "--force", "origin", "HEAD:data")


def run_git_simulation(workdir: str | Path | None = None) -> dict:
    manager = tempfile.TemporaryDirectory(prefix="nse-git-persistence-") if workdir is None else None
    base = Path(manager.name if manager else workdir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    remote = base / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True,
                   text=True, capture_output=True)

    runner_a = base / "runner-a"
    runner_a.mkdir()
    _write(runner_a, "data/raw/prices.csv", "ticker,close\nABC.NS,100\n")
    _write(runner_a, "data/persistence/monthly_usage.json",
           json.dumps({"months": {"2026-12": {"runs_started": 1}}}, sort_keys=True))
    _write(runner_a, "dashboard/data/dashboard.json", '{"technical": []}')
    stage_a = base / "stage-a"
    result_a = prepare_publication(runner_a, base / "no-previous-state", stage_a, True)
    _publish(stage_a, remote, "initial research state")

    # A new, empty runner clones the actual local remote branch.
    runner_b = base / "runner-b"
    _git(base, "clone", "--branch", "data", str(remote), str(runner_b))
    if not (runner_b / "data/raw/prices.csv").is_file():
        raise AssertionError("Fresh runner did not restore market data from data branch")
    _write(runner_b, "data/raw/prices.csv", "ticker,close\nABC.NS,100\nABC.NS,105\n")
    _write(runner_b, "data/persistence/monthly_usage.json",
           json.dumps({"months": {"2026-12": {"runs_started": 2}}}, sort_keys=True))
    _write(runner_b, "dashboard/data/dashboard.json", '{"technical": [{"ticker":"ABC.NS"}]}')
    stage_b = base / "stage-b"
    result_b = prepare_publication(runner_b, runner_b, stage_b, True)
    _publish(stage_b, remote, "updated research state")

    # Another clean runner must receive the second publication.
    runner_c = base / "runner-c"
    _git(base, "clone", "--branch", "data", str(remote), str(runner_c))
    prices = (runner_c / "data/raw/prices.csv").read_text(encoding="utf-8")
    ledger = json.loads((runner_c / "data/persistence/monthly_usage.json").read_text())
    if "ABC.NS,105" not in prices or ledger["months"]["2026-12"]["runs_started"] != 2:
        raise AssertionError("Second runner recovery failed")

    # Failure case: a partial current workspace must not overwrite last-good data.
    failed_workspace = base / "failed-workspace"
    _write(failed_workspace, "data/raw/prices.csv", "PARTIAL CORRUPT DATA\n")
    _write(failed_workspace, "data/persistence/monthly_usage.json",
           json.dumps({"months": {"2026-12": {"runs_started": 3, "runs_failed": 1}}}, sort_keys=True))
    failure_stage = base / "failure-stage"
    failure_result = prepare_publication(failed_workspace, runner_c, failure_stage, False)
    retained_prices = (failure_stage / "data/raw/prices.csv").read_text(encoding="utf-8")
    failed_ledger = json.loads((failure_stage / "data/persistence/monthly_usage.json").read_text())
    if "PARTIAL CORRUPT" in retained_prices:
        raise AssertionError("Failed run overwrote last-known-good market data")
    if failed_ledger["months"]["2026-12"]["runs_started"] != 3:
        raise AssertionError("Failed-run usage ledger was not advanced")

    report = {
        "simulation": "passed", "remote_type": "local_git_bare_repository",
        "publish_cycles": 2, "fresh_runner_restores": 2,
        "monthly_ledger_runs_after_restore": 2,
        "updated_market_data_survived": True,
        "failed_run_preserved_last_good_data": True,
        "failed_run_ledger_was_retained": True,
        "github_remote_tested": False, "external_services_used": False,
        "initial_publish_mode": result_a["mode"],
        "second_publish_mode": result_b["mode"],
        "failure_publish_mode": failure_result["mode"],
    }
    if manager:
        manager.cleanup()
    return report


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir")
    args = parser.parse_args()
    print(json.dumps(run_git_simulation(args.workdir), indent=2))


if __name__ == "__main__":
    main()
