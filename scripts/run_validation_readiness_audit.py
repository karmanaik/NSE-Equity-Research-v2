"""Audit whether archived Yahoo snapshots can support point-in-time fundamentals testing."""
import json
from datetime import UTC, datetime

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.readiness import audit_fundamental_backtest_readiness


def main() -> None:
    settings = load_settings()
    data_dir = resolve_project_path("data/raw/fundamentals")
    snapshots = []
    if data_dir.exists():
        for path in sorted(data_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    snapshots.append(payload)
            except (OSError, json.JSONDecodeError):
                continue
    result = audit_fundamental_backtest_readiness(snapshots)
    result["audit_timestamp_utc"] = datetime.now(UTC).isoformat()
    result["source"] = "locally archived Yahoo Finance fundamental snapshots"
    report_dir = resolve_project_path(settings["data"]["reports_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)
    output = report_dir / "fundamental_backtest_readiness.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
