from __future__ import annotations

import json
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe_registry import (
    build_universe_readiness_report,
    load_registry,
    load_sector_mapping,
)


def _latest_coverage(processed_dir):
    files = sorted(processed_dir.glob("universe_history_coverage_*.csv"))
    if not files:
        return None, None
    path = files[-1]
    return pd.read_csv(path), path


def main() -> None:
    settings = load_settings()
    registry_path = resolve_project_path("data/persistence/universe_verification_registry.csv")
    processed_dir = resolve_project_path(settings["data"]["processed_dir"])
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    registry = load_registry(registry_path)
    history, history_path = _latest_coverage(processed_dir)
    mapping = load_sector_mapping(resolve_project_path("config/sector_mapping.yaml"))
    report, summary = build_universe_readiness_report(
        registry, sector_mapping=mapping, history_coverage=history
    )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    csv_path = processed_dir / f"universe_readiness_{stamp}.csv"
    json_path = reports_dir / f"universe_readiness_{stamp}.json"
    report.to_csv(csv_path, index=False)
    summary.update({
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "registry_path": str(registry_path),
        "history_coverage_source": str(history_path) if history_path else None,
        "readiness_csv": str(csv_path),
    })
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
