# Build 29 — Candidate Batch Control & First-Universe Readiness

## Purpose
Build 29 adds an offline, consolidated view of the candidate universe so the operator can see which stage each candidate has reached and what should happen next. It does not perform Yahoo requests, reserve usage budget, alter the verification registry, modify historical data, or promote securities.

## New files
- `src/nse_equity_research/common/candidate_batch.py`
- `scripts/build_candidate_batch_report.py`
- `tests/test_candidate_batch.py`

## Run
```bash
python scripts/build_candidate_batch_report.py
```
Optional input overrides:
```bash
python scripts/build_candidate_batch_report.py \
  --candidate-file config/yahoo_ticker_candidates.csv \
  --registry-file data/persistence/universe_verification_registry.csv \
  --history-file data/processed/universe_history_coverage_YYYYMMDDTHHMMSSZ.csv \
  --active-file config/universe_active.csv
```

## Outputs
- `data/reports/candidate_batch_status_latest.csv`
- `data/reports/candidate_batch_status_latest.json`

The CSV joins the maintained candidate list with the latest available identity registry, pre-promotion history capture status, latest history coverage audit, and active-universe file. It reports the next action and blockers for each candidate. It also shows whether a local Parquet history file exists when the historical directory is available.

## Interpretation
1. `never_checked` / non-verified identity → run the budgeted candidate-verification queue.
2. Yahoo identity verified but history capture not successful → retry pre-promotion history capture through the budgeted queue.
3. History capture successful but coverage not passed → run the history coverage audit and investigate the data-quality report.
4. History quality passed → complete the human review and inspect the detailed promotion gate report.
5. Promotion remains a separate, explicit, ticker-by-ticker action. This report never promotes.

The report distinguishes `history_file_exists` from audited history quality: a file existing is not proof that it is complete or valid. It also preserves the project's Yahoo-only limitation: Yahoo metadata cannot certify current NSE listing status or complete NSE universe coverage.

## Budget and safety
- Zero provider requests and zero usage-budget reservations.
- No changes to the existing six-runs / 90-reserved-minutes monthly limits, per-run timeout, candidate batch size, or persistence ceilings.
- No change to the empty `config/universe_active.csv`.
- No automatic promotion of seed candidates.
- No research workflow is made runnable with an empty active universe.

## Current known state
At build time the five sample candidates remain unverified in the persistent registry and no active tickers are approved. Build 29 therefore produces an actionable status report but does not claim that any ticker has passed live Yahoo verification. The first real expansion still requires the user to initiate the budgeted candidate-verification mode, inspect generated history and quality reports, complete manual review, and explicitly promote only selected eligible tickers.
