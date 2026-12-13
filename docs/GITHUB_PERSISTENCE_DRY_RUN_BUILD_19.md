# Build 19 — Git persistence dry-run and budget boundary hardening

## Scope

Build 19 validates the data-branch persistence protocol against a local bare Git remote. It does not contact GitHub and does not require a token.

## Dry-run sequence

1. Runner A creates a synthetic market-data file, dashboard payload, and monthly usage ledger.
2. The publication staging logic prepares a clean data-branch state and pushes it to a local bare remote.
3. Runner B starts empty, clones the `data` branch, verifies restoration, adds a synthetic market-data revision, and publishes the updated state.
4. Runner C starts empty and verifies that the second publication and updated monthly ledger survive restoration.
5. A simulated failed run attempts to publish partial/corrupt market data. The staging logic retains the previous known-good data and dashboard while advancing only the usage ledger.

## Monthly budget accounting

- Accounting month is now determined in `Asia/Kolkata`.
- The UTC-to-IST month boundary is tested explicitly.
- Naive timestamps are rejected.
- Default monthly pipeline ceiling remains six runs and 90 reserved minutes.
- Scheduled GitHub Actions cron remains `30 12 * * 0` UTC (18:00 IST on Sunday).

## Current budget configuration

| Control | Value |
|---|---:|
| Runs per month | 6 |
| Reserved runtime per month | 90 minutes |
| Reserved runtime per run | 15 minutes |
| Workflow timeout | 15 minutes |
| Snapshot ceiling | 100 MB |
| Persistence checkout ceiling | 250 MB |
| Warning threshold | 80% |

These are project-level safeguards, not a live GitHub billing meter. The 250 MB preflight measures the checked-out persistence workspace (including its `.git` directory as observed by `du`); it is not a direct measurement of GitHub's server-side object storage. Force-pushing a rolling branch does not prove that all unreachable remote Git objects are immediately reclaimed.

## Validation boundary

The local bare remote tests Git clone, commit, push, restoration, and last-good-state handling. It does not test GitHub authentication, repository `contents: write` permission, branch protection, Actions concurrency semantics, public repository quotas, or actual remote storage usage. Those require a later controlled GitHub dry run.
