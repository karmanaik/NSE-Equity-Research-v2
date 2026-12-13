# Build 32 — Offline environment preflight and run-readiness gate

## Purpose

Build 32 adds a read-only preflight that checks the execution environment before a GitHub Actions run reserves monthly usage or makes Yahoo Finance requests. It is designed to prevent a repeat of the previous missing-`yfinance` failure consuming a monthly run.

## Run locally

```bash
python scripts/run_environment_preflight.py --mode candidate_verification
```

For the approved-universe research workflow:

```bash
python scripts/run_environment_preflight.py --mode research_pipeline
```

Optional JSON report:

```bash
python scripts/run_environment_preflight.py \
  --mode candidate_verification \
  --output data/reports/environment_preflight_latest.json
```

## Checks

- Python version is 3.11 or 3.12.
- Required project distributions are installed and discoverable.
- `yfinance` imports successfully and exposes a callable `Ticker` factory.
- YAML configuration files parse.
- Candidate CSV has required columns, nonempty candidates, unique Yahoo tickers, `.NS` suffixes and `NSE` exchange labels.
- Active-universe CSV schema is valid. Research mode additionally requires at least one active row.
- Usage-budget configuration and persisted ledger are readable.

## Safety properties

- No Yahoo/network requests are made.
- No budget reservation is created or modified.
- No candidate registry, market history or active-universe file is modified.
- A failed critical check exits with status code 2.
- GitHub Actions runs this check after dependency installation and before the budget preflight step.
- This is an environment check, not proof that Yahoo is reachable or that any ticker is valid/currently listed on NSE.

## Operational flow

1. Install dependencies on the GitHub-hosted runner.
2. Run this offline preflight.
3. For research mode, validate the active universe.
4. Reserve monthly budget.
5. Execute the selected workflow mode.
6. Persist reports and close the usage record.

The existing monthly limits remain unchanged: six runs, 90 reserved minutes, 15 minutes per run, 100 MB snapshot ceiling and 250 MB persistence checkout ceiling. All Yahoo request paths continue to share the same project-level ledger.

## Validation

The test suite includes mocked ready/missing-dependency cases, empty active-universe protection, invalid candidate-row protection and a check that the usage ledger is byte-for-byte unchanged by preflight. Tests do not make live Yahoo requests.
