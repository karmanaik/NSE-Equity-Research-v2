# Build 20 — Controlled GitHub persistence integration test

## Purpose

Build 20 hardens the manually triggered, synthetic-only integration workflow. It is designed to verify real GitHub branch write/read behavior across independent GitHub-hosted runners without invoking Yahoo Finance or touching production research data.

## Safety controls

- The workflow requires the exact manual confirmation string `RUN_SYNTHETIC_PERSISTENCE_TEST` before attempting any remote write.
- It creates a uniquely named temporary branch using the workflow run ID and attempt number.
- The branch contains only a small synthetic ZIP snapshot and a marker declaring `test_only: true`.
- The fresh runner checks the marker's run ID and enforces a 5 MiB maximum for the test snapshot before restoration.
- A recovery receipt is committed to the temporary branch by the second runner.
- A third runner verifies the receipt and snapshot checksum.
- Cleanup validates the exact run-specific branch marker before deleting that temporary branch. It never targets the permanent `data` branch.
- Workflow concurrency prevents two copies of this integration test from overlapping.

## How to run after publishing the project to GitHub

1. Open **Actions** in the repository.
2. Select **Persistence integration dry run (synthetic data only)**.
3. Choose **Run workflow**.
4. Enter `RUN_SYNTHETIC_PERSISTENCE_TEST` in the confirmation field.
5. Start the workflow and inspect all four jobs, including cleanup.

The repository's Actions setting **Workflow permissions** must allow read and write access to repository contents, or the workflow's `contents: write` permission must be permitted by organization policy. Branch protection or rulesets must not block creation/deletion of the uniquely named test branches.

## Expected successful result

- Synthetic branch published.
- Snapshot restored on a fresh runner.
- Recovery receipt published.
- Receipt and checksum verified on another fresh runner.
- Temporary test branch deleted.

## What this does not prove

- It does not validate the permanent `data` branch workflow or the Yahoo Finance pipeline.
- It does not validate repository-level billing, Actions minute usage, total Git object storage, or GitHub account quotas.
- It does not prove the 250 MB checkout ceiling is a remote storage ceiling.
- It does not run the technical or fundamental engines.
- No GitHub-hosted workflow has been executed from this development environment. A successful result requires the user to publish the project and manually run this workflow.
