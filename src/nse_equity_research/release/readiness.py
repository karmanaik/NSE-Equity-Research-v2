"""Offline release-readiness checks; never contacts a market-data provider."""
from __future__ import annotations

import csv
import json
import sys
import tomllib
from pathlib import Path

from packaging.requirements import Requirement

REQUIRED_FILES = [
    "README.md",
    "requirements.txt",
    ".gitignore",
    "RELEASE_MANIFEST.json",
    ".github/workflows/ci.yml",
    ".github/workflows/monthly-budgeted-pipeline.yml",
    ".github/workflows/persistence-integration-dry-run.yml",
    ".github/workflows/deploy-pages.yml",
    "config/settings.yaml",
    "config/usage_budget.yaml",
    "config/universe_active.csv",
    "dashboard/index.html",
    "dashboard/assets/app.js",
    "dashboard/assets/styles.css",
    "dashboard/data/dashboard.json",
    "scripts/build_release_evidence_report.py",
    "scripts/reconcile_yahoo_universe.py",
    "src/nse_equity_research/common/universe_ledger.py",
    "docs/RELEASE_ACCEPTANCE_EVIDENCE_BUILD_54.md",
    "docs/UNIVERSE_INTELLIGENCE_BUILD_55.md",
    "BUILD_54_NOTES.md",
    "BUILD_55_NOTES.md",
]


def _dependency_names(values: list[str]) -> set[str]:
    """Return normalized package names from PEP 508 requirement strings."""
    return {
        Requirement(str(value)).name.lower().replace("_", "-")
        for value in values
    }


def _active_universe_check(
    path: Path,
) -> tuple[bool, bool, int, list[str]]:
    """Validate the active-universe CSV without contacting data providers."""
    required = {"symbol", "yahoo_ticker", "verification_status"}
    errors: list[str] = []

    if not path.is_file():
        return False, False, 0, [
            f"Active universe file is missing: {path}"
        ]

    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            headers = set(reader.fieldnames or [])
            if not required.issubset(headers):
                return False, False, 0, [
                    "Active universe CSV is missing required columns."
                ]
            rows = list(reader)
    except (OSError, csv.Error, UnicodeError) as exc:
        return False, False, 0, [
            f"Active universe CSV could not be read: {exc}"
        ]

    if not rows:
        return True, False, 0, []

    symbols: list[str] = []
    tickers: list[str] = []

    for index, row in enumerate(rows, start=2):
        symbol = (row.get("symbol") or "").strip().upper()
        ticker = (row.get("yahoo_ticker") or "").strip().upper()
        status = (
            (row.get("verification_status") or "").strip().casefold()
        )

        if not symbol:
            errors.append(f"Row {index}: symbol is empty.")
        if not ticker.endswith(".NS") or len(ticker) <= 3:
            errors.append(
                f"Row {index}: yahoo_ticker is missing or not "
                "a valid .NS ticker."
            )
        if status != "approved_for_research":
            errors.append(
                f"Row {index}: verification_status is not "
                "approved_for_research."
            )

        symbols.append(symbol)
        tickers.append(ticker)

    if len(symbols) != len(set(symbols)):
        errors.append("Active universe contains duplicate symbols.")
    if len(tickers) != len(set(tickers)):
        errors.append("Active universe contains duplicate Yahoo tickers.")

    return not errors, True, len(rows), errors


def audit_release_readiness(
    root: Path,
    python_version: tuple[int, int] | None = None,
) -> dict:
    """Run offline release-readiness checks for a repository root."""
    root = Path(root).resolve()
    version = python_version or (
        sys.version_info.major,
        sys.version_info.minor,
    )

    pyproject_path = root / "pyproject.toml"
    if not pyproject_path.is_file():
        pyproject = {}
    else:
        try:
            pyproject = tomllib.loads(
                pyproject_path.read_text(encoding="utf-8")
            )
        except (OSError, tomllib.TOMLDecodeError):
            pyproject = {}

    project = pyproject.get("project", {})

    missing_files = [
        item for item in REQUIRED_FILES
        if not (root / item).is_file()
    ]

    requires = project.get("requires-python", "")
    python_supported = (
        version >= (3, 11)
        and version < (3, 14)
        and requires == ">=3.11,<3.14"
    )

    package_version = project.get("version", "")
    init_path = root / "src/nse_equity_research/__init__.py"
    try:
        init_text = (
            init_path.read_text(encoding="utf-8")
            if init_path.is_file()
            else ""
        )
    except OSError:
        init_text = ""

    init_version_ok = bool(
        package_version
        and f'__version__ = "{package_version}"' in init_text
    )

    deps = _dependency_names(project.get("dependencies", []))
    requirements_path = root / "requirements.txt"
    req_lines: list[str] = []

    if requirements_path.is_file():
        try:
            for line in requirements_path.read_text(
                encoding="utf-8"
            ).splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "-")):
                    req_lines.append(
                        Requirement(line).name.lower().replace("_", "-")
                    )
        except (OSError, UnicodeError, ValueError):
            req_lines = []

    requirements_cover_dependencies = deps.issubset(set(req_lines))

    active_path = root / "config/universe_active.csv"
    (
        active_schema_valid,
        active_universe_populated,
        active_count,
        active_errors,
    ) = _active_universe_check(active_path)

    manifest_path = root / "RELEASE_MANIFEST.json"
    try:
        manifest = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path.is_file()
            else {}
        )
    except (OSError, json.JSONDecodeError):
        manifest = {}

    validation = (
        manifest.get("validation", {})
        if isinstance(manifest, dict)
        else {}
    )
    persistence = (
        validation.get("github_actions_persistence_integration", {})
        if isinstance(validation, dict)
        else {}
    )
    jobs = (
        persistence.get("jobs", {})
        if isinstance(persistence, dict)
        else {}
    )

    required_jobs = {
        "publish-synthetic-state",
        "restore-on-fresh-runner",
        "verify-second-fresh-runner",
        "cleanup-temporary-branch",
    }

    persistence_passed = (
        isinstance(persistence, dict)
        and isinstance(jobs, dict)
        and persistence.get("status") == "USER_CONFIRMED_PASS"
        and required_jobs.issubset(jobs)
        and all(jobs.get(job) == "PASS" for job in required_jobs)
    )

    checks = {
        "required_release_files_present": not missing_files,
        "package_version_consistent": init_version_ok,
        "requirements_cover_project_dependencies": (
            requirements_cover_dependencies
        ),
        "active_universe_schema_valid": active_schema_valid,
        "active_universe_records_valid": not active_errors,
    }

    blockers: list[str] = []

    if not python_supported:
        blockers.append(
            "Run acceptance tests on Python 3.11, 3.12 or 3.13; "
            "current runtime is outside the declared support range."
        )

    if not active_universe_populated:
        blockers.append(
            "Active universe is empty; no genuine market-data "
            "research run can be accepted."
        )
    elif active_errors:
        blockers.append(
            "Active universe contains invalid or unapproved records; "
            "correct them before acceptance testing."
        )

    blockers.append(
        "Yahoo ingestion, provider availability and data correctness "
        "require a separately authorised live acceptance run."
    )

    if not persistence_passed:
        blockers.append(
            "GitHub Actions persistence across fresh runners requires "
            "a successful synthetic remote-branch integration workflow."
        )

    blockers.append(
        "Historical strategy performance and point-in-time/"
        "survivorship controls remain unproven."
    )

    acceptance_ready = (
        all(checks.values())
        and python_supported
        and active_universe_populated
        and not active_errors
        and persistence_passed
    )

    return {
        "audit_type": "offline_release_readiness",
        "network_requests": 0,
        "usage_budget_reserved": False,
        "package_version": package_version,
        "python_runtime": f"{version[0]}.{version[1]}",
        "declared_python_range": requires,
        "checks": checks,
        "static_status": "PASS" if all(checks.values()) else "FAIL",
        "environment_checks": {
            "python_runtime_supported": python_supported,
        },
        "environment_status": (
            "SUPPORTED" if python_supported else "UNSUPPORTED"
        ),
        "missing_files": missing_files,
        "active_universe_count": active_count,
        "active_universe_populated": active_universe_populated,
        "active_universe_errors": active_errors,
        "completed_validations": {
            "github_actions_fresh_runner_persistence": persistence_passed,
            "github_actions_persistence_evidence_basis": (
                persistence.get("evidence_basis")
                if isinstance(persistence, dict)
                else None
            ),
            "github_actions_run_id_recorded": (
                bool(persistence.get("run_id"))
                if isinstance(persistence, dict)
                else False
            ),
        },
        "acceptance_status": (
            "READY_FOR_ACCEPTANCE_TESTING"
            if acceptance_ready
            else "BLOCKED"
        ),
        "acceptance_blockers": blockers,
        "limitations": [
            (
                "Static checks do not prove provider reachability, data quality, "
                "browser rendering or strategy profitability."
            ),
            (
                "Yahoo screener candidate observations are not a certified or "
                "complete NSE security master."
            ),
            (
                "An empty active universe is not treated as a successful "
                "research run."
            ),
            (
                "GitHub Actions persistence evidence may be user-confirmed "
                "from a screenshot and is not independently queried by this "
                "offline audit."
            ),
            (
                "READY_FOR_ACCEPTANCE_TESTING means prerequisites for a live "
                "acceptance exercise are present; it does not mean production "
                "acceptance or strategy validation is complete."
            ),
        ],
    }
