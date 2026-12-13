"""Offline release-readiness checks; never contacts a market-data provider."""
from __future__ import annotations

import csv
import json
import sys
import tomllib
from pathlib import Path


def audit_release_readiness(root: Path, python_version: tuple[int, int] | None = None) -> dict:
    root = Path(root).resolve()
    version = python_version or (sys.version_info.major, sys.version_info.minor)
    pyproject_path = root / "pyproject.toml"
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    project = pyproject.get("project", {})
    required_files = [
        "README.md", "requirements.txt", ".gitignore",
        ".github/workflows/ci.yml",
        ".github/workflows/monthly-budgeted-pipeline.yml",
        ".github/workflows/persistence-integration-dry-run.yml",
        ".github/workflows/deploy-pages.yml",
        "config/settings.yaml", "config/usage_budget.yaml",
        "config/universe_active.csv", "dashboard/index.html",
        "dashboard/assets/app.js", "dashboard/assets/styles.css",
        "dashboard/data/dashboard.json", "scripts/build_release_evidence_report.py",
        "docs/RELEASE_ACCEPTANCE_EVIDENCE_BUILD_54.md", "BUILD_54_NOTES.md",
    ]
    missing_files = [item for item in required_files if not (root / item).is_file()]
    requires = project.get("requires-python", "")
    python_supported = version >= (3, 11) and version < (3, 14) and requires == ">=3.11,<3.14"
    package_version = project.get("version", "")
    init_text = (root / "src/nse_equity_research/__init__.py").read_text(encoding="utf-8")
    init_version_ok = f'__version__ = "{package_version}"' in init_text
    deps = {str(item).split(">=")[0].strip().lower() for item in project.get("dependencies", [])}
    req_lines = []
    for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "-")):
            req_lines.append(line.split(">=")[0].split("==")[0].strip().lower())
    requirements_cover_dependencies = deps.issubset(set(req_lines))
    active_path = root / "config/universe_active.csv"
    with active_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        active_rows = list(reader)
        active_header_ok = bool(reader.fieldnames and {"symbol", "yahoo_ticker", "verification_status"}.issubset(reader.fieldnames))
    active_universe_populated = len(active_rows) > 0
    checks = {
        "required_release_files_present": not missing_files,
        "package_version_consistent": bool(package_version and init_version_ok),
        "requirements_cover_project_dependencies": requirements_cover_dependencies,
        "active_universe_schema_valid": active_header_ok,
    }
    manifest_path = root / "RELEASE_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    validation = manifest.get("validation", {})
    persistence = validation.get("github_actions_persistence_integration", {})
    persistence_jobs = persistence.get("jobs", {}) if isinstance(persistence, dict) else {}
    required_persistence_jobs = {
        "publish-synthetic-state", "restore-on-fresh-runner",
        "verify-second-fresh-runner", "cleanup-temporary-branch",
    }
    persistence_passed = (
        isinstance(persistence, dict)
        and persistence.get("status") == "USER_CONFIRMED_PASS"
        and required_persistence_jobs.issubset(persistence_jobs)
        and all(persistence_jobs.get(job) == "PASS" for job in required_persistence_jobs)
    )
    blockers = []
    if not python_supported:
        blockers.append("Run acceptance tests on Python 3.11, 3.12 or 3.13; current runtime is outside the declared support range.")
    if not active_universe_populated:
        blockers.append("Active universe is empty; no genuine market-data research run can be accepted.")
    blockers.append("Yahoo ingestion, provider availability and data correctness require a separately authorised live acceptance run.")
    if not persistence_passed:
        blockers.append("GitHub Actions persistence across fresh runners requires a successful synthetic remote-branch integration workflow.")
    blockers.append("Historical strategy performance and point-in-time/survivorship controls remain unproven.")
    return {
        "audit_type": "offline_release_readiness",
        "network_requests": 0,
        "usage_budget_reserved": False,
        "package_version": package_version,
        "python_runtime": f"{version[0]}.{version[1]}",
        "declared_python_range": requires,
        "checks": checks,
        "static_status": "PASS" if all(checks.values()) else "FAIL",
        "environment_checks": {"python_runtime_supported": python_supported},
        "environment_status": "SUPPORTED" if python_supported else "UNSUPPORTED",
        "missing_files": missing_files,
        "active_universe_count": len(active_rows),
        "active_universe_populated": active_universe_populated,
        "completed_validations": {
            "github_actions_fresh_runner_persistence": persistence_passed,
            "github_actions_persistence_evidence_basis": persistence.get("evidence_basis") if isinstance(persistence, dict) else None,
            "github_actions_run_id_recorded": bool(persistence.get("run_id")) if isinstance(persistence, dict) else False,
        },
        "acceptance_status": "READY_FOR_ACCEPTANCE_TESTING" if all(checks.values()) and python_supported and active_universe_populated else "BLOCKED",
        "acceptance_blockers": blockers,
        "limitations": [
            "Static checks do not prove provider reachability, data quality, browser rendering or strategy profitability.",
            "An empty active universe is not treated as a successful research run.",
            "GitHub Actions persistence evidence is user-confirmed from a screenshot; the workflow run ID was not captured and is not independently queried by this offline audit.",
        ],
    }
