# Ingestion reliability — Build 52

This build hardens the existing injected-fetcher ingestion path without enabling network access.

## Retry policy
Retries remain bounded by `max_attempts`. Exponential delay and jitter are capped by `max_backoff_seconds`. If an exception exposes a numeric `retry_after` attribute, the larger of the jittered delay and provider hint is used, still capped by the configured maximum.

## OHLCV integrity
Incoming bars are checked for positive OHLC prices, non-negative volume, and coherent high/low relationships. Missing values are not filled or converted to zero. Incomplete values remain visible to the existing quality assessment; impossible numeric relationships reject the ticker's incoming batch.

## Interrupted Parquet writes
A stale `.parquet.tmp` file is not trusted as a completed snapshot. On the next successful write it is removed and rebuilt from the merged existing plus incoming history, then atomically replaces the target file.

## Scope limitations
These offline tests do not prove Yahoo availability, real provider throttling behaviour, full NSE coverage, strategy profitability, or point-in-time/survivorship correctness.
