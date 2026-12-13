# Build 27 — Rotating Universe Verification & Readiness

## Purpose

Build 27 adds a persistent, bounded verification queue for Yahoo Finance NSE-style
candidate tickers. It does not create an NSE-certified security master and does not
claim that Yahoo's India screener contains every currently listed NSE equity.

## Components

- `src/nse_equity_research/common/universe_registry.py`
  - Persistent CSV registry with first-seen, last-checked, next-check, attempt,
    failure-streak, status, company-name and sector metadata.
  - Rotating due queue, ordered so never-checked and oldest-checked candidates
    are processed first.
  - Refresh intervals: verified 30 days; history-only/inconclusive 7 days;
    unsupported/unverified 3 days; provider errors 1 day.
  - Company-name normalization and possible alias/rename review flags. These
    are heuristic flags only and never merge or suppress symbols.
  - Keyword-based sector-model classification using the existing sector map.
  - Readiness status and coverage summaries.
- `config/universe_verification.yaml`: batch size, pacing, retry and history rules.
- `scripts/run_universe_verification_queue.py`: bounded Yahoo verification.
- `scripts/build_universe_readiness_report.py`: local report generation without
  Yahoo requests or monthly budget consumption.

## Commands

Preview the next due batch without making Yahoo requests or reserving monthly budget:

```bash
python scripts/run_universe_verification_queue.py --dry-run
```

Verify up to the configured batch size (default 20):

```bash
python scripts/run_universe_verification_queue.py
```

Override the batch size, up to the configured hard maximum of 100:

```bash
python scripts/run_universe_verification_queue.py --batch-size 10
```

Build the local readiness report:

```bash
python scripts/build_universe_readiness_report.py
```

## Outputs

- `data/persistence/universe_verification_registry.csv`
- `data/reports/universe_verification_queue_<timestamp>.json`
- `data/processed/universe_readiness_<timestamp>.csv`
- `data/reports/universe_readiness_<timestamp>.json`

The registry is intended to persist on the existing dedicated `data` branch
alongside the monthly usage ledger. The budgeted workflow now runs a five-ticker
rotating batch, then audits local history and emits the readiness report. Actual
remote GitHub persistence remains unverified until the workflow is executed in
the user's repository.

## Budget controls

A non-empty standalone live verification queue reserves one run using the
existing `config/usage_budget.yaml` gate before any Yahoo ticker requests. The
standalone default batch size is 20, requests are sequential and paced at one
second, and each execution reserves 15 minutes. The project-wide monthly ceiling
remains six runs and 90 reserved minutes. A dry run and local readiness-report
generation make no Yahoo requests and do not consume the monthly run allowance.

The existing budgeted GitHub workflow invokes a smaller batch of five tickers
using its already-created parent reservation. This avoids double-counting a
single workflow execution against the six-run monthly ceiling. The internal
`--budget-already-reserved` mode is accepted only when both GitHub Actions and
the explicit parent-reservation environment flag are present.

A queue with no due candidates exits before budget reservation. A batch can be
limited manually; it cannot exceed the configured maximum of 100.

## Interpretation and limitations

- `yahoo_equity_verified` means Yahoo returned history and metadata matching the
  project's equity/INR/Indian-exchange checks. It does not independently certify
  current NSE listing status.
- Missing Yahoo history cannot distinguish a delisted security from an
  unsupported, renamed, temporarily unavailable or mistyped symbol. The report
  deliberately uses `...not_confirmed` statuses rather than calling a symbol
  delisted.
- Matching normalized company names are possible aliases, not proof of one
  legal issuer. No automatic merging occurs.
- Company-name changes are review flags, not verified ticker-renaming events.
- Sector/industry classifications depend on Yahoo metadata and a keyword map;
  `unclassified` is retained rather than guessed.
- Historical coverage status is joined from the latest local coverage CSV when
  available. Without a proper NSE trading calendar, the audit does not claim
  session-level completeness.
- The current candidate CSV still contains five seed candidates. Build 27 adds
  the queue and readiness process; it does not itself discover or verify more
  tickers.
- Live Yahoo calls and actual GitHub Actions persistence were not performed in
  the build environment.
