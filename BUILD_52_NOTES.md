# Build 52 — Ingestion Reliability and Recovery

Package version: 0.35.0

## Changes
- Bounded exponential backoff with jitter that never exceeds the configured maximum.
- Honor provider `retry_after` hints while enforcing the same maximum delay.
- Add OHLCV integrity checks for non-positive prices, negative volume, and impossible high/low relationships. Missing values remain missing; no imputation is performed.
- Reject structurally invalid incoming bars before persistence.
- Recover safely from stale temporary Parquet files by rebuilding the temporary snapshot from the merged history before atomic replacement.
- Add offline tests for capped backoff, retry-after, integrity failures, and missing-value preservation.

## Safety boundaries
- No live Yahoo Finance requests were made or authorized.
- The active universe remains empty.
- Synthetic/injected fetchers are used for tests.

## Validation status
The authoring runtime does not include DuckDB, PyArrow, or Ruff. Full dependency-enabled validation must be run in the user's Python 3.13 environment and GitHub Actions before Build 52 is accepted.
