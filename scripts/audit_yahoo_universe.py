import json
import logging
from datetime import UTC, datetime

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import (
    build_universe_audit,
    load_candidate_universe,
    universe_coverage_summary,
)

logger = logging.getLogger(__name__)



def main() -> None:
    settings = load_settings()
    candidate_path = resolve_project_path(settings["universe"].get("candidate_file", "config/yahoo_ticker_candidates.csv"))
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    processed_dir = resolve_project_path(settings["data"]["processed_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    candidates = load_candidate_universe(candidate_path)
    pause = float(settings["data"].get("request_pause_seconds", 1.0))

    # Keep requests sequential and paced to reduce avoidable rate limiting.
    import time

    from nse_equity_research.common.universe import verify_yahoo_ticker

    def paced_verifier(ticker: str) -> dict:
        result = verify_yahoo_ticker(ticker)
        time.sleep(pause)
        return result

    audit = build_universe_audit(candidates, verifier=paced_verifier)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    csv_path = processed_dir / f"yahoo_universe_audit_{timestamp}.csv"
    json_path = reports_dir / f"yahoo_universe_coverage_{timestamp}.json"
    audit.to_csv(csv_path, index=False)
    summary = universe_coverage_summary(audit)
    summary.update({
        "provider": "yfinance/Yahoo Finance",
        "candidate_file": str(candidate_path),
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "audit_csv": str(csv_path),
    })
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    logger.info("Saved ticker audit to %s", csv_path)


if __name__ == "__main__":
    main()
