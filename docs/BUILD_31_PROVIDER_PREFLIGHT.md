# Build 31 — Provider Dependency Preflight and Execution Safety

## Purpose

Build 31 hardens the first live Yahoo candidate-verification path after Build 30's execution environment lacked the `yfinance` package and could not reach package repositories.

## Changes

- The candidate-verification CLI checks that `yfinance` is import-discoverable before reserving monthly usage budget.
- Missing `yfinance` now produces an actionable dependency-install message and exits before budget reservation.
- A batch with provider verification errors or candidate-history capture errors is recorded as a failed run rather than a successful run.
- The GitHub Actions `candidate_verification` mode is the only mode that executes the rotating candidate-verification queue. The `research_pipeline` mode no longer performs an unnecessary candidate batch before running the approved-universe research engines.
- GitHub Actions already sets up Python 3.12 and installs `requirements.txt` before budget preflight. This remains the recommended internet-connected execution environment.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
PYTHONPATH=src python scripts/run_universe_verification_queue.py --dry-run --batch-size 5
PYTHONPATH=src python scripts/run_universe_verification_queue.py --batch-size 5
```

The final command makes live Yahoo requests and consumes one monthly run. Do not run it until dependencies are installed and internet access is available.

## Run through GitHub Actions

1. Push the project to the intended GitHub repository.
2. Open Actions → `Budgeted research pipeline and candidate verification`.
3. Select `candidate_verification`.
4. Run the workflow manually.
5. Review the candidate verification, history capture, coverage, readiness and promotion reports on the `data` persistence branch.

The workflow installs dependencies before reserving budget and uses Python 3.12. It remains bounded to the configured five-candidate batch and existing monthly budget.

## Safety and limitations

- No live Yahoo requests were made while creating this build.
- No ticker is promoted automatically.
- Yahoo metadata does not certify current NSE listing status or universe completeness.
- `config/universe_active.csv` remains unchanged and empty until actual verification, history quality checks, manual review and explicit promotion.
- The monthly ledger from the previous failed attempt is retained; this build does not reset or erase the consumed run.

## Recovery of the previous environment-only failure

The earlier execution recorded the exact `No module named 'yfinance'` message against the five candidates and applied the normal short provider-error retry delay. Build 31 recognises only that exact missing-package signature and makes those candidates immediately retryable in memory. It does not rewrite the registry until a real verification run proceeds, does not erase the historical message, and does not reset or refund the already-consumed monthly run. If `yfinance` is still unavailable, the command exits before budget reservation and leaves both the registry and monthly ledger unchanged.
