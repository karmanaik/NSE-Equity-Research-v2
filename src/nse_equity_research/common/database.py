from pathlib import Path

import duckdb

SCHEMA_SQL = '''
CREATE TABLE IF NOT EXISTS securities (
    security_id VARCHAR PRIMARY KEY,
    exchange VARCHAR NOT NULL,
    symbol VARCHAR NOT NULL,
    company_name VARCHAR,
    yahoo_ticker VARCHAR,
    verification_status VARCHAR NOT NULL DEFAULT 'pending',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_verified_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS security_symbol_history (
    history_id VARCHAR PRIMARY KEY,
    security_id VARCHAR NOT NULL,
    yahoo_ticker VARCHAR NOT NULL,
    valid_from DATE,
    valid_to DATE,
    mapping_status VARCHAR NOT NULL,
    source VARCHAR NOT NULL DEFAULT 'yfinance',
    recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS universe_audit_runs (
    audit_id VARCHAR PRIMARY KEY,
    run_timestamp TIMESTAMP NOT NULL,
    candidate_count INTEGER NOT NULL,
    yahoo_equity_verified_count INTEGER NOT NULL,
    history_only_count INTEGER NOT NULL,
    unverified_count INTEGER NOT NULL,
    candidate_file VARCHAR NOT NULL,
    coverage_claim VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_ohlcv (
    yahoo_ticker VARCHAR NOT NULL,
    trade_date DATE NOT NULL,
    open DOUBLE,
    high DOUBLE,
    low DOUBLE,
    close DOUBLE,
    adj_close DOUBLE,
    volume BIGINT,
    dividends DOUBLE,
    stock_splits DOUBLE,
    retrieved_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    provider VARCHAR NOT NULL DEFAULT 'yfinance',
    PRIMARY KEY (yahoo_ticker, trade_date)
);

CREATE TABLE IF NOT EXISTS ingestion_log (
    ingestion_id BIGINT PRIMARY KEY,
    dataset VARCHAR NOT NULL,
    yahoo_ticker VARCHAR,
    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    status VARCHAR NOT NULL,
    records_received INTEGER DEFAULT 0,
    error_message VARCHAR
);
'''


def initialise_database(database_path: str | Path) -> Path:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(SCHEMA_SQL)
    finally:
        connection.close()
    return path
