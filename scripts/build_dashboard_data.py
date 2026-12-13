"""Export existing research reports into the static dashboard data contract."""
from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.dashboard.exporter import build_dashboard_payload


def main() -> None:
    settings = load_settings()
    reports = resolve_project_path(settings["data"]["reports_dir"])
    output = resolve_project_path("dashboard/data/dashboard.json")
    payload = build_dashboard_payload(reports, output)
    print({
        "output": str(output),
        "technical_rows": len(payload["technical"]["rows"]),
        "fundamental_rows": len(payload["fundamental"]["rows"]),
        "generated_at_utc": payload["generated_at_utc"],
    })


if __name__ == "__main__":
    main()
