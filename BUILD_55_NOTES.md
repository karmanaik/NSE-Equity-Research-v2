# Build 55 — Historical Yahoo Candidate Inventory and Reconciliation

Package version: 0.38.0

## Changes
- Added an append-by-run Yahoo screener candidate observation ledger.
- Added a current candidate registry with first/last seen, runs seen, latest-run presence, and metadata drift flags.
- Added a CLI to reconcile saved discovery CSV/JSON outputs without new network calls.
- Added idempotent run IDs and duplicate/malformed ticker diagnostics.
- Preserved the distinction between Yahoo candidate history and a complete NSE security master.
- Missing-from-latest-run symbols are not labelled delisted.

## Safety boundaries
- No Yahoo requests or usage-budget reservations.
- No changes to candidate inputs, verification registry, manual review, active universe, or research engines.
- No automatic promotion.
- No workflow or schedule changes.

## Validation
- New synthetic unit tests added for additions, absence, metadata changes, idempotency, malformed/duplicate rows, and screener truncation diagnostics.
- Full dependency-enabled test suite and Ruff validation are pending execution in the user's environment.
