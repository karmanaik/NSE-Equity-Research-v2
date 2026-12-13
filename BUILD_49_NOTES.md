# Build 49 notes

Build 49 fixes the DuckDB persistence failure reported during Build 48 local
acceptance and retains the new database integration coverage.

## Changes

- `DuckDBMarketDataStore.persist_prices()` now supplies `retrieved_at` and
  `provider` as ordinary incoming-row fields. The upsert uses
  `excluded.retrieved_at` and `excluded.provider` rather than placing
  `CURRENT_TIMESTAMP` expressions inside the `ON CONFLICT` clause. This
  avoids the DuckDB binder failure observed in the user's Build 48 run.
- Added regression assertions that persisted rows contain a retrieval
  timestamp and the `yfinance` provider marker.
- Replaced `timezone.utc` with `datetime.UTC` in the new integration tests to
  satisfy the project's Ruff configuration.
- Bumped package version from 0.32.0 to 0.32.1.

## Validation in the authoring environment

- Existing suite excluding both DuckDB-dependent modules: 260 passed.
- Database integration tests: not rerun here because DuckDB is unavailable in
  this runtime and network installation is blocked.
- Ruff: not run here because Ruff is unavailable in this runtime.
- Python 3.13 is outside the project's declared support range (>=3.11,<3.13).

The SQL change is prepared to address the exact DuckDB binder error reported
against Build 48, but it must be confirmed by running both database test
modules on Python 3.11 or 3.12 with the dependencies installed.

No live Yahoo Finance requests are required. No request budget was reserved.
Build 49 is not release-accepted until the local database tests, full test
suite, and Ruff check pass.
