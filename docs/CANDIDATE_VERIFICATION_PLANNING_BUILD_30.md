# Build 30 — Budget-aware candidate verification planning

## Purpose
Build 30 adds a non-mutating operational preflight for the first real candidate verification batch. It combines the due queue with the current monthly usage ledger and persistence-directory size. It is designed to make the budget implications visible before the user starts a live Yahoo verification run.

## Run
```bash
python scripts/prepare_candidate_verification.py --batch-size 5
```
The batch size must be between 1 and the configured maximum. The default is five, matching the bounded candidate-verification workflow.

## Output
`data/reports/candidate_verification_plan_latest.json`

The report contains:
- Due tickers and whether identity verification is due.
- Prior verification status.
- Expected work stages, including conditional two-year history capture.
- Current monthly run count and remaining run allowance.
- Actual and reserved minutes, proposed reservation, and projected total.
- Current persistence-directory size versus the configured ceiling.
- Budget blockers and warning-threshold notices.
- Explicit counters proving that planning itself made no network requests, budget reservations, registry changes, history changes, or promotions.

## Execution semantics
An `eligible_for_budgeted_execution` plan means only that the current local ledger and persistence-size checks do not block one reserved run at planning time. It is not a reservation, does not lock the budget, and can become stale if another run starts or persistence grows. The actual queue must still call the existing `preflight()` function at execution time. That function reserves the run before Yahoo requests.

After reviewing the plan, the actual live run remains a separate action:
```bash
python scripts/run_universe_verification_queue.py --batch-size 5
```
This command makes Yahoo requests and reserves from the monthly usage ledger. Do not bypass the budget preflight. In GitHub Actions, use the `candidate_verification` workflow mode, which shares the same project ledger.

## Unchanged constraints
- Yahoo Finance via `yfinance` remains the only market-data provider.
- Six runs/month, 90 reserved minutes/month, 15 minutes reserved per run.
- Five candidates per GitHub candidate-verification batch.
- 100 MB snapshot ceiling and 250 MB persistence checkout ceiling.
- No broker integration, order placement, or live trading.
- Candidate verification does not certify current NSE listing status or complete NSE coverage.
- No automatic promotion; manual review and explicit ticker-by-ticker promotion remain mandatory.
- `config/universe_active.csv` remains empty until candidates pass all gates and are explicitly promoted.

## Validation
Unit tests cover eligible planning, run/runtime budget blockers, and empty queues. The planning CLI is run locally against the current project state. No live Yahoo request or GitHub Actions run is part of this build.
