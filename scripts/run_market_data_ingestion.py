import json
import logging

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.database import initialise_database
from nse_equity_research.common.ingestion import IngestionConfig, run_market_data_ingestion
from nse_equity_research.common.universe import load_active_universe


def main() -> None:
    settings = load_settings()
    data_cfg = settings["data"]
    logging.basicConfig(level=settings.get("logging", {}).get("level", "INFO"))
    active_path = resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv"))
    active = load_active_universe(active_path)

    database_path = resolve_project_path(data_cfg["database_path"])
    initialise_database(database_path)
    cfg = IngestionConfig(
        initial_period=data_cfg.get("initial_period", "5y"),
        interval=data_cfg.get("interval", "1d"),
        max_attempts=int(data_cfg.get("max_attempts", 4)),
        backoff_seconds=float(data_cfg.get("backoff_seconds", 2.0)),
        max_backoff_seconds=float(data_cfg.get("max_backoff_seconds", 30.0)),
        request_pause_seconds=float(data_cfg.get("request_pause_seconds", 1.0)),
        auto_adjust=bool(data_cfg.get("auto_adjust", False)),
        actions=bool(data_cfg.get("actions", True)),
    )
    summary = run_market_data_ingestion(
        active["yahoo_ticker"].tolist(),
        resolve_project_path("data/historical/market"), database_path, cfg,
        reports_dir=resolve_project_path(data_cfg["reports_dir"]),
    )
    print(json.dumps(summary, indent=2))
    if summary["successful"] == 0 and summary["no_new_data"] == 0:
        raise SystemExit("All ticker ingestions failed; inspect the JSON report.")


if __name__ == "__main__":
    main()
