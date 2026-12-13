from __future__ import annotations

import json

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.universe import load_active_universe


def main() -> None:
    settings = load_settings()
    path = resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv"))
    active = load_active_universe(path)
    print(json.dumps({
        "status": "active_universe_ready",
        "active_universe_file": str(path),
        "approved_ticker_count": len(active),
        "tickers": active["yahoo_ticker"].tolist(),
    }, indent=2))


if __name__ == "__main__":
    main()
