# Offline ingestion acceptance — Build 51

Build 51 adds an end-to-end, no-network acceptance runner around the existing injectable market-data ingestion pipeline.

The runner checks:
1. Synthetic initial ingestion and normalized Parquet output.
2. Parquet readback and preservation of the expected two daily bars.
3. Incremental overlap request and same-date revision replacement without duplicate dates.
4. Empty provider response handling without deleting previously stored history.
5. DuckDB OHLCV persistence and revised closing-price upsert.
6. Run-level and ticker-level audit persistence, including an isolated synthetic ticker failure.
7. Unique JSON report paths for fast consecutive ingestion runs.

Run `python scripts/run_ingestion_acceptance.py`. The default workspace is temporary and removed after the result is produced. To retain artifacts, pass `--workdir` pointing to an empty directory.

This test is deliberately offline. It does not authorise Yahoo Finance requests or activate any securities in the research universe. A separate, explicitly approved live-provider acceptance remains necessary.
