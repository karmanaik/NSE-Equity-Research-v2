from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.common.database import initialise_database


def main() -> None:
    settings = load_settings()
    database_path = resolve_project_path(settings["data"]["database_path"])
    created = initialise_database(database_path)
    print(f"Database initialised: {created}")


if __name__ == "__main__":
    main()
