# Build 51 — Offline Market-Data Ingestion Acceptance

## Scope
- Add a reproducible, fully offline acceptance runner for market-data ingestion and persistence.
- Exercise synthetic first-load ingestion, Parquet persistence/readback, incremental overlap, duplicate-date revision, empty-response history preservation, DuckDB OHLCV upsert, and ticker/run audit records.
- Verify a synthetic ticker failure is isolated and recorded.
- Make ingestion report filenames collision-resistant when multiple runs start within the same second.
- Bump package version to 0.34.0.

## Safety boundaries
- The acceptance runner injects a synthetic fetcher and does not import or contact yfinance.
- It writes to a temporary workspace by default. A supplied `--workdir` must be empty and retains artifacts there.
- It does not populate or modify `config/universe_active.csv`, reserve usage budget, or make live market-data requests.
- Live Yahoo acceptance, complete NSE coverage, historical strategy validation, and point-in-time/survivorship controls remain separate and unapproved.

## Run
```bash
python scripts/run_ingestion_acceptance.py
python -m pytest -q
python -m ruff check .
python scripts/audit_release_readiness.py
```

## Acceptance interpretation
A passing offline acceptance run proves the synthetic ingestion/persistence path works in the tested environment. It does not prove Yahoo Finance availability, live data correctness, complete market coverage, or strategy profitability.
