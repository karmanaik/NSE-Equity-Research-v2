# Build 10 — Market-data ingestion and orchestration

## Scope

The pipeline ingests daily market history from Yahoo Finance only. It processes the
user-maintained candidate list after the universe audit; it is not an NSE security
master and does not prove complete exchange coverage.

## Processing sequence

1. Load candidates marked `yahoo_equity_verified`.
2. Initialize the DuckDB schema.
3. For each unique ticker, load its local Parquet history if present.
4. If history exists, request data from five calendar days before its latest date;
   otherwise request the configured initial period (default five years).
5. Retry provider exceptions with bounded exponential backoff and jitter.
6. Treat a valid empty response as `no_new_data` (normal on holidays/weekends).
7. Normalize Yahoo columns and retain raw OHLC, adjusted close, volume, dividends,
   split events and retrieval timestamp.
8. Merge by `(yahoo_ticker, trade_date)`, preferring the latest retrieval.
9. Assess price quality, write Parquet atomically, and upsert received bars into DuckDB.
10. Record per-ticker and run-level outcomes and emit a JSON report.

## Data representations

- `Open`, `High`, `Low`, `Close`: Yahoo's unadjusted daily OHLC as returned with
  `auto_adjust=False`.
- `Adj Close`: Yahoo's adjusted close field; it is not an executable price.
- `Dividends`, `Stock Splits`: Yahoo corporate-action columns, retained as received.
- `retrieved_at_utc`: retrieval timestamp, not publication time or exchange timestamp.

The pipeline does not synthesize missing bars or infer corporate actions. It does not
claim that Yahoo adjustments are a complete authoritative corporate-action ledger.

## Persistence

Per-ticker files are stored under `data/historical/market/`. DuckDB stores daily bars
in `daily_ohlcv`, per-ticker run outcomes in `pipeline_ticker_runs`, and run summaries
in `pipeline_runs`.

Parquet is written to a temporary sibling file and renamed after a successful write.
DuckDB uses `(yahoo_ticker, trade_date)` as the bar key and replaces overlapping rows.

## Retry and rate control

- Default maximum attempts: 4.
- Default base backoff: 2 seconds, exponentially increasing and capped at 30 seconds.
- Small random jitter is added to retry delays.
- A configurable pause is applied between ticker requests.
- Requests are sequential; no uncontrolled parallel downloads are used.

## Known limitations

- Yahoo Finance can throttle, revise, omit or change data without notice.
- A ticker marked verified by Yahoo is not independently certified as currently NSE-listed.
- Incremental overlap is five calendar days; older provider revisions are not automatically
  discovered. Rebuild historical files to refresh older ranges when required.
- DuckDB and Parquet files on GitHub Actions are ephemeral unless explicitly restored
  from a durable storage location. The workflow only uploads 30-day artifacts.
- No live provider run was performed during this build; network behaviour remains unverified.
- Full NSE coverage, survivorship-free historical membership and persistent production
  storage remain unresolved.
