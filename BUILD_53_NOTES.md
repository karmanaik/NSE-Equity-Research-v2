# Build 53 — GitHub Actions Persistence and Recovery Validation

Package version: 0.36.0

## Changes
- Bind the temporary persistence branch marker to the exact GitHub repository, workflow run ID, and run attempt.
- Include the workflow run attempt in the recovery receipt and verify it on a separate fresh runner.
- Make recovery non-destructive: refuse to restore into a non-empty workspace rather than deleting existing contents.
- Harden cleanup so it deletes only the exact temporary branch whose marker matches this repository, run ID, and attempt.
- Add offline tests for workspace preservation, attempt mismatch rejection, and workflow safety guards.

## Remote acceptance procedure
- The workflow is manual-only and requires the exact confirmation string `RUN_SYNTHETIC_PERSISTENCE_TEST`.
- It creates a uniquely named temporary branch containing only a synthetic snapshot and marker.
- A second runner restores the snapshot and commits a recovery receipt.
- A third runner verifies the receipt and checksum.
- A cleanup job deletes only the exact verified temporary branch.

## Safety boundaries
- No Yahoo Finance requests are made by this workflow.
- No production market data or active-universe files are copied into the test snapshot.
- No changes to the `main` branch are made by the integration workflow.
- No live market-data acceptance or active-universe activation is included.
- Usage budget remains unreserved; expected cost is ₹0 under normal GitHub Actions free-tier usage, subject to GitHub account limits and policy.

## Validation status
- Local Ruff, full tests, and offline acceptance must be run by the user.
- The remote fresh-runner integration is NOT accepted until the user manually dispatches the workflow and confirms all four jobs pass, including cleanup.
