"""Capture the currently approved Yahoo subset as an auditable timestamped snapshot."""
import argparse

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.research_scope import (
    capture_current_universe_snapshot,
    load_csv_if_exists,
)
from nse_equity_research.common.universe import load_active_universe


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/persistence/universe_membership_snapshots.csv")
    args = parser.parse_args()
    settings = load_settings()
    active_path = resolve_project_path(settings["universe"].get("active_file", "config/universe_active.csv"))
    active = load_active_universe(active_path)
    output = resolve_project_path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    combined, result = capture_current_universe_snapshot(active, load_csv_if_exists(output))
    temp = output.with_suffix(output.suffix + ".tmp")
    combined.to_csv(temp, index=False)
    temp.replace(output)
    print({**result, "output": str(output)})


if __name__ == "__main__":
    main()
