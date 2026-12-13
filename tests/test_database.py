from pathlib import Path

import duckdb

from nse_equity_research.common.database import initialise_database


def test_initialise_database_creates_tables(tmp_path: Path):
    db_path = tmp_path / "test.duckdb"
    initialise_database(db_path)
    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        tables = {
            row[0] for row in connection.execute("SHOW TABLES").fetchall()
        }
    finally:
        connection.close()
    assert {"securities", "daily_ohlcv", "ingestion_log"} <= tables
