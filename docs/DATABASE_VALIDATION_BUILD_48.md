# Build 48 — Database validation

## Scope

Build 48 adds focused integration tests for the DuckDB persistence layer:

- Database schema initialization.
- Creation of the market-data and ingestion-audit tables.
- Daily OHLCV persistence.
- Idempotent upsert behavior for an existing ticker/date key.
- Latest stored trading-date lookup.
- Ingestion run and per-ticker audit-event persistence.

These tests require the declared runtime dependencies `duckdb` and `pandas`.
Parquet read/write paths additionally require `pyarrow`.

## Supported Python runtime

The project declares Python `>=3.11,<3.13`. Use Python 3.11 or 3.12.
Python 3.13 is outside the declared support range and is not an acceptance
runtime for this build.

## Windows / Git Bash validation

From the project root, create and activate a clean environment using Python 3.12:

```bash
py -3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Run the database integration tests first:

```bash
python -m pytest -q tests/test_database.py tests/test_market_store.py
```

Then run the complete suite:

```bash
python -m pytest -q
```

Finally run lint and compilation:

```bash
python -m ruff check .
python -m compileall -q src scripts tests
```

## Acceptance criteria

- Both database test modules pass without being skipped.
- The full test suite passes.
- Ruff reports `All checks passed!`.
- Compilation completes without errors.

## Current validation limitation

The Build 48 authoring environment has Python 3.13 and does not have DuckDB or
PyArrow installed. Network access is unavailable, so these dependencies could
not be installed here. The new database integration tests are therefore
prepared but must be executed in the supported Python 3.11/3.12 environment
before database validation can be marked PASS.

No live Yahoo Finance requests are required for these tests. They use temporary
local DuckDB databases and do not consume the project's Yahoo request budget.
