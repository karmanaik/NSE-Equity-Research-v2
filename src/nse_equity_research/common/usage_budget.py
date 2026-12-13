"""Local, month-scoped usage controls for the free-tier research pipeline.

The ledger is designed to live on the dedicated persistence branch. It is an
operational guardrail, not a live GitHub billing meter.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_LIMITS = {
    "max_runs_per_month": 6,
    "max_reserved_minutes_per_month": 90,
    "reserved_minutes_per_run": 15,
    "max_snapshot_mb": 100,
    "max_persistence_branch_mb": 250,
    "warning_percent": 80,
}


def _month(now: datetime | None = None) -> str:
    """Return the accounting month in India Standard Time (project home market)."""
    instant = now or datetime.now(UTC)
    if instant.tzinfo is None:
        raise ValueError("Usage timestamps must be timezone-aware")
    return instant.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m")


def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": "1.0.0", "months": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("months", {}), dict):
        raise TypeError("Usage ledger has an invalid structure")
    return data


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
        Path(name).replace(path)
    finally:
        Path(name).unlink(missing_ok=True)


def directory_size_bytes(paths: list[str | Path], root: str | Path = ".") -> int:
    base = Path(root).resolve()
    total = 0
    for raw in paths:
        candidate = (base / raw).resolve()
        if candidate != base and base not in candidate.parents:
            raise ValueError(f"Usage path escapes root: {raw}")
        if candidate.is_file():
            total += candidate.stat().st_size
        elif candidate.is_dir():
            total += sum(p.stat().st_size for p in candidate.rglob("*") if p.is_file())
    return total


def preflight(ledger_path: str | Path, limits: dict[str, Any] | None = None,
              persistence_size_bytes: int = 0, now: datetime | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_LIMITS, **(limits or {})}
    path = Path(ledger_path)
    ledger = _read(path)
    month = _month(now)
    state = ledger.setdefault("months", {}).setdefault(month, {
        "runs_started": 0, "runs_completed": 0, "runs_failed": 0,
        "actual_minutes": 0.0, "reserved_minutes": 0.0,
        "snapshot_bytes_total": 0, "last_run": None, "reservations": [],
    })
    branch_mb = persistence_size_bytes / (1024 * 1024)
    if branch_mb >= float(cfg["max_persistence_branch_mb"]):
        raise RuntimeError(f"Persistence branch budget reached: {branch_mb:.1f} MB / {cfg['max_persistence_branch_mb']} MB")
    if state["runs_started"] >= int(cfg["max_runs_per_month"]):
        raise RuntimeError(f"Monthly run limit reached: {state['runs_started']} / {cfg['max_runs_per_month']}")
    reserve = float(cfg["reserved_minutes_per_run"])
    if float(state["actual_minutes"]) + float(state["reserved_minutes"]) + reserve > float(cfg["max_reserved_minutes_per_month"]):
        raise RuntimeError("Monthly reserved runtime budget would be exceeded")
    run_id = f"{month}-{state['runs_started'] + 1:02d}"
    reservation = {"run_id": run_id, "reserved_minutes": reserve,
                   "started_at_utc": (now or datetime.now(UTC)).isoformat(), "status": "running"}
    state["runs_started"] += 1
    state["reserved_minutes"] += reserve
    state["reservations"].append(reservation)
    state["last_run"] = run_id
    _atomic_write(path, ledger)
    warning_at_runs = math.ceil(int(cfg["max_runs_per_month"]) * float(cfg["warning_percent"]) / 100)
    warning_at_minutes = float(cfg["max_reserved_minutes_per_month"]) * float(cfg["warning_percent"]) / 100
    warnings = []
    if state["runs_started"] >= warning_at_runs:
        warnings.append("Monthly run count has reached the configured warning threshold")
    if float(state["actual_minutes"]) + float(state["reserved_minutes"]) >= warning_at_minutes:
        warnings.append("Monthly reserved runtime has reached the configured warning threshold")
    if branch_mb >= float(cfg["max_persistence_branch_mb"]) * float(cfg["warning_percent"]) / 100:
        warnings.append("Persistence branch checkout size has reached the configured warning threshold")
    return {"allowed": True, "month": month, "run_id": run_id,
            "runs_remaining": int(cfg["max_runs_per_month"]) - state["runs_started"],
            "reserved_minutes": reserve, "branch_size_mb": round(branch_mb, 2),
            "warnings": warnings}


def finish_run(ledger_path: str | Path, run_id: str, actual_minutes: float,
               snapshot_bytes: int = 0, success: bool = True,
               limits: dict[str, Any] | None = None, now: datetime | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_LIMITS, **(limits or {})}
    path = Path(ledger_path)
    ledger = _read(path)
    month = run_id[:7]
    state = ledger.get("months", {}).get(month)
    if not state:
        raise ValueError(f"No usage ledger entry for run {run_id}")
    reservation = next((r for r in state["reservations"] if r["run_id"] == run_id), None)
    if reservation is None or reservation["status"] != "running":
        raise ValueError(f"Run reservation not found or already closed: {run_id}")
    minutes = max(0.0, float(actual_minutes))
    state["reserved_minutes"] = max(0.0, float(state["reserved_minutes"]) - float(reservation["reserved_minutes"]))
    state["actual_minutes"] = round(float(state["actual_minutes"]) + minutes, 2)
    state["snapshot_bytes_total"] += max(0, int(snapshot_bytes))
    state["runs_completed" if success else "runs_failed"] += 1
    reservation.update({"status": "completed" if success else "failed",
                        "finished_at_utc": (now or datetime.now(UTC)).isoformat(),
                        "actual_minutes": round(minutes, 2), "snapshot_bytes": max(0, int(snapshot_bytes))})
    _atomic_write(path, ledger)
    snapshot_mb = int(snapshot_bytes) / (1024 * 1024)
    warning = snapshot_mb >= float(cfg["max_snapshot_mb"]) * float(cfg["warning_percent"]) / 100
    return {"run_id": run_id, "status": reservation["status"],
            "actual_minutes": round(minutes, 2), "month_actual_minutes": state["actual_minutes"],
            "snapshot_mb": round(snapshot_mb, 2), "snapshot_warning": warning}


def monthly_report(ledger_path: str | Path, month: str | None = None,
                   limits: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = {**DEFAULT_LIMITS, **(limits or {})}
    ledger = _read(Path(ledger_path))
    key = month or _month()
    state = ledger.get("months", {}).get(key, {})
    runs = int(state.get("runs_started", 0))
    minutes = float(state.get("actual_minutes", 0.0)) + float(state.get("reserved_minutes", 0.0))
    warnings = []
    if runs >= math.ceil(int(cfg["max_runs_per_month"]) * float(cfg["warning_percent"]) / 100):
        warnings.append("Monthly run count is at or above the warning threshold")
    if minutes >= float(cfg["max_reserved_minutes_per_month"]) * float(cfg["warning_percent"]) / 100:
        warnings.append("Monthly runtime is at or above the warning threshold")
    return {"month": key, "runs_started": runs,
            "runs_completed": state.get("runs_completed", 0), "runs_failed": state.get("runs_failed", 0),
            "max_runs_per_month": cfg["max_runs_per_month"],
            "actual_minutes": state.get("actual_minutes", 0.0),
            "reserved_minutes": state.get("reserved_minutes", 0.0),
            "max_reserved_minutes_per_month": cfg["max_reserved_minutes_per_month"],
            "snapshot_bytes_total": state.get("snapshot_bytes_total", 0),
            "max_snapshot_mb": cfg["max_snapshot_mb"],
            "warning_percent": cfg["warning_percent"], "warnings": warnings,
            "reservations": state.get("reservations", [])}
