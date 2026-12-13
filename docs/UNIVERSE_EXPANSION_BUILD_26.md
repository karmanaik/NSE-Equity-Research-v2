# Build 26 — Yahoo Candidate Discovery and Universe Coverage

## Objective

Expand the manually maintained five-symbol seed using Yahoo Finance's own India equity screener, while keeping a strict distinction between discovery candidates, Yahoo-verifiable instruments, and locally complete price histories.

## Yahoo-only discovery

Run:

```bash
python scripts/discover_yahoo_universe.py
```

Defaults are deliberately bounded to two Yahoo screener pages of up to 250 results each. The custom Yahoo query is `region=IN` and equity quote type; only `.NS` symbols are retained. Yahoo's screener can return dynamic and capped results, so discovery is a candidate-generation method, not a complete NSE security master.

The script writes a timestamped CSV and JSON report under `data/processed/`. It does not modify the configured candidate file by default. To append new candidates while preserving existing manually maintained rows:

```bash
python scripts/discover_yahoo_universe.py --promote
```

`--max-pages` is capped at 8 and `--page-size` at 250. Discovery is sequential and pauses between pages. It does not make one request per candidate. It is a separate manually run operation and reserves one run from the same six-run monthly project budget; it is not added to the weekly pipeline automatically.

Each candidate records the Yahoo source, discovery timestamp, Yahoo exchange, quote type, currency, sector, industry and market-cap field when supplied. These fields are provider metadata, not independently verified issuer classifications. Screener presence does not prove current exchange listing status or correct issuer mapping.

## Verification stages

The existing `scripts/audit_yahoo_universe.py` remains the separate history-and-metadata verification stage. A candidate is only eligible for the project's verified ticker audit if Yahoo returns recent history and metadata meeting the existing rules: `EQUITY`, `INR`, and an Indian exchange identifier. Even that status is explicitly Yahoo-provider verification, not exchange certification.

## Local historical coverage

Run:

```bash
python scripts/run_universe_coverage_audit.py
```

This reads the supplied candidate file and existing `data/historical/market/*.parquet` files. It reports per-ticker row counts, first/last dates, age of latest bar, duplicate dates, missing/invalid OHLC rows, largest observed calendar gap, sector/industry availability and a conservative status (`no_history`, `stale_history`, `sparse_history`, `history_needs_quality_review`, `history_available_quality_checks_passed`, etc.).

It deliberately does not calculate a trading-session coverage percentage because no authoritative exchange holiday/session calendar is in scope. Large observed calendar gaps are diagnostics, not proof of missing sessions.

## Monthly limits

The discovery script calls the existing monthly usage `preflight` before any Yahoo request and closes the reservation on success or failure. It shares the existing limits: six runs/month, 90 reserved minutes/month, 15 minutes reserved per run, 100 MB snapshot ceiling, 250 MB persistence checkout ceiling and 80% warning threshold. These are project guardrails, not a live GitHub account billing meter.

## What is not claimed

- No claim of all-NSE or exhaustive universe coverage.
- No claim that Yahoo screener results are stable or exhaustive.
- No claim that Yahoo's sector/industry labels are authoritative.
- No claim that history row count equals expected exchange-session coverage.
- No automatic ingestion of newly discovered candidates before separate verification.
- No live Yahoo or GitHub run was performed during this build; tests use injected screener responses and synthetic Parquet files.

## Outputs

- `data/processed/yahoo_screener_discovery_<timestamp>.csv`
- `data/processed/yahoo_screener_discovery_<timestamp>.json`
- `data/processed/universe_history_coverage_<timestamp>.csv`
- `data/reports/universe_history_coverage_<timestamp>.json`
