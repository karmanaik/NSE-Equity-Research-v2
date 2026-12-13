# Build 18 — Persistence recovery acceptance simulation

## Objective

Prove that research state can be transferred between clean, ephemeral runner
workspaces without depending on the original runner's filesystem. Preserve the
monthly usage ledger as part of that state so the monthly guardrail cannot reset
merely because a GitHub-hosted runner is replaced.

## Changes

- Expanded the default checksummed snapshot contents to include `data/processed`
  and `data/persistence`, in addition to raw, historical, reports, database and
  dashboard data.
- Added `scripts/simulate_persistence.py` and the reusable simulation module
  `src/nse_equity_research/common/persistence_simulation.py`.
- Added automated tests for the snapshot scope and three-workspace recovery.
- The simulation creates initial market/report/ledger/dashboard state in runner
  A, snapshots it, restores into clean runner B, updates market data and monthly
  usage, snapshots again, then restores into clean runner C and verifies every
  restored file against the snapshot's SHA-256 manifest.

## Run locally

```bash
pip install -e .
python scripts/simulate_persistence.py
```

Alternatively, before installing the package:

```bash
PYTHONPATH=src python scripts/simulate_persistence.py
```

The command prints a JSON acceptance report. A successful run reports:

- `simulation: passed`
- `runner_workspaces: 3`
- `monthly_ledger_runs_after_restore: 2`
- `market_data_update_survived: true`
- `all_final_file_checksums_match: true`
- `external_services_used: false`

An optional `--workdir PATH` keeps the temporary runner folders for inspection.

## Validation performed for Build 18

- 92 automated tests passed, excluding `tests/test_database.py` because DuckDB
  integration was not available in this execution environment.
- Python compilation passed.
- Dashboard JavaScript syntax check passed.
- Three-workspace persistence simulation passed; all six fixture files were
  restored and matched their SHA-256 manifest on runner C.
- Simulation used synthetic fixture data and made no Yahoo Finance or GitHub
  network calls.

## Boundaries and remaining acceptance tests

This validates the local snapshot/restore mechanism and that the monthly usage
ledger is included in snapshots. It does **not** prove that GitHub's `data`
branch can be read/written by the user's repository token, that GitHub Actions
concurrency and branch publishing work remotely, or that real DuckDB/Parquet
files can be opened after restore. Those require the first repository-side
workflow run and a subsequent recovery run. No actual market data was fetched.

The project's monthly limits remain self-imposed controls (6 runs, 90 reserved
minutes, 15-minute job timeout, 100 MB snapshot ceiling, 250 MB persistence
checkout ceiling). They are not an account-wide GitHub billing meter or a
promise that all GitHub services remain free.
