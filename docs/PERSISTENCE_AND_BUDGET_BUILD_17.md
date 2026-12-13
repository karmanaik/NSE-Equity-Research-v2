# Build 17 — Rolling persistence branch and monthly usage guardrails

## Objective

Retain the latest research state between ephemeral GitHub Actions runs while
keeping the operating target at ₹0/month. Technical and fundamental screening
remain independent. Yahoo Finance via `yfinance` remains the only market-data
provider.

## Persistence design

- A dedicated `data` branch stores the current `data/raw`, `data/historical`,
  `data/processed`, `data/reports`, `data/database`, `data/persistence`, and
  exported dashboard JSON.
- A run restores those paths before ingestion, then publishes the updated state.
- The `data` branch is deliberately a **rolling snapshot**, not an archival Git
  history: the workflow creates a fresh one-commit branch state and force-pushes
  it. Historical market/fundamental records must therefore be retained inside
  the data files themselves, not inferred from Git commit history.
- The main code branch is not modified by the scheduled data workflow.
- GitHub Actions concurrency prevents two pipeline executions from publishing
  simultaneously.
- The workflow requires `contents: write` and repository Actions settings that
  permit `GITHUB_TOKEN` to write contents. The first real run must verify this.

## Monthly budget defaults

These are deliberately conservative **project guardrails**, not GitHub's plan
allowances:

| Control | Default |
|---|---:|
| Pipeline runs | 6 / month |
| Reserved runtime | 90 minutes / month |
| Reservation per run | 15 minutes |
| Snapshot archive ceiling | 100 MB |
| Persistence branch working-size ceiling | 250 MB |
| Warning threshold | 80% |
| Schedule | Weekly, Sunday 18:00 IST |

Manual runs and scheduled runs share the same ledger. A preflight reservation is
written before Yahoo requests begin. The completion step reconciles reserved
minutes to observed elapsed minutes and records success/failure and snapshot
size. The ledger rolls over by UTC calendar month (`YYYY-MM`).

## What the budget does and does not measure

It measures this project's run count, elapsed time from the budget preflight
through the final pipeline step, snapshot size, and pre-run persistence checkout
size. It excludes checkout/setup/package-install time and unrelated CI runs. It
does **not** read GitHub's account billing meter, aggregate usage from unrelated
repositories, or guarantee a financial hard stop at the account level. Warning
messages are emitted at the configured 80% thresholds; the preflight blocks new
runs when the run, reserved-runtime, or persistence-size ceiling is reached. Public-repository standard GitHub-hosted runner
usage is currently documented as free; Actions artifact storage remains subject
to plan limits. Check the current GitHub billing page and account-level budget
settings before enabling the workflow.

## Operational commands

```bash
python scripts/manage_usage_budget.py report
python scripts/manage_usage_budget.py preflight --persistence-size-bytes 0
```

The workflow itself runs `preflight` before any Yahoo Finance ingestion and
`finish` after the pipeline. Do not manually run `preflight` merely to inspect
limits: it reserves a run. Use `report` for read-only inspection.

## Storage and retention policy

- No Actions artifacts are used as permanent storage.
- The `data` branch is a single rolling snapshot to reduce Git history growth.
- The historical data files and fundamental snapshots remain inside the branch
  and are subject to the 250 MB working-size ceiling.
- If the branch approaches the ceiling, ingestion stops. Do not silently delete
  historical data; review retention/compression policy first.
- GitHub's underlying object cleanup is not instantaneous, so the working-size
  check is a practical guardrail, not a hard guarantee of server-side storage.

## Workflow consolidation

All independent Yahoo-backed manual workflows from earlier builds have been
removed from `.github/workflows` so they cannot bypass the shared monthly gate.
Their scripts remain available for local execution. The budgeted pipeline runs
universe audit, market ingestion, technical screening, fundamental snapshot
retrieval, fundamental analysis, peer screening, dashboard export and snapshot
packaging. CI tests remain separate; on a public repository standard hosted
runners are documented as free, but their runtime is not included in the
project's Yahoo-pipeline ledger.

## First-run acceptance checklist

1. Create/allow the `data` branch through the workflow's first successful run.
2. Confirm repository Actions setting allows `GITHUB_TOKEN` content writes.
3. Confirm the workflow can restore and publish a subsequent run.
4. Confirm `data/persistence/monthly_usage.json` survives between runs.
5. Confirm dashboard JSON is present on the data branch and Pages can serve it.
6. Inspect branch size and monthly ledger after the first run.

Until these checks are completed in the user's GitHub repository, remote
persistence is implemented but not yet operationally verified.
