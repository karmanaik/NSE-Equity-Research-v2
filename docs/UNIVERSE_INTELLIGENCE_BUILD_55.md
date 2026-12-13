# Build 55 — Historical Yahoo Candidate Inventory and Reconciliation

## Objective

Build 55 adds a persistent, append-by-run observation ledger for Yahoo Finance
India equity screener discoveries. It makes repeated candidate discovery useful
without implying that Yahoo's screener is a complete or authoritative NSE
security master.

## New command

After running `scripts/discover_yahoo_universe.py`, reconcile its saved CSV and
matching JSON summary:

```bash
python scripts/reconcile_yahoo_universe.py \
  --discovery-csv data/processed/yahoo_screener_discovery_<timestamp>.csv \
  --summary-json data/processed/yahoo_screener_discovery_<timestamp>.json
```

Optional `--run-id` provides a stable idempotency key. Re-running the same
observation with the same run ID replaces that run's rows instead of duplicating
them. The default ledger directory is
`data/persistence/yahoo_candidate_ledger/`.

## Outputs

- `candidate_observations.csv`: one row per candidate per discovery run.
- `candidate_registry.csv`: first/last seen, number of runs observed, latest-run
  presence, provider metadata, and metadata-change flags.
- `reconciliation_<run_id>.json`: additions, duplicates, malformed rows,
  historical inventory size, and source pagination diagnostics when supplied.

## Interpretation and safeguards

- A ticker not returned in the latest run is labelled
  `not_observed_latest_run`; it is never labelled delisted or inactive.
- Metadata changes are review flags, not proof of issuer identity changes.
- Only `.NS` symbols are accepted into this NSE-style candidate ledger.
- Reconciliation makes no network calls and consumes no monthly usage budget.
- The ledger does not modify the candidate CSV, verification registry, manual
  review file, active universe, or research-engine inputs.
- Yahoo screener results remain bounded and dynamic. The historical union of
  observations is a Yahoo candidate inventory, not complete NSE coverage.
- Discovery and reconciliation outputs should be persisted using the existing
  `data` branch workflow; no new workflow or scheduled job is enabled here.

## Acceptance

Unit tests cover first/last seen tracking, additions, latest-run absence,
metadata drift, duplicate/malformed rows, idempotency and pagination warnings.
Synthetic tests do not establish live Yahoo coverage or current NSE listing
status.
