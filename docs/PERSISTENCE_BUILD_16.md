# Build 16 — Snapshot integrity and persistence boundary

## Objective
Provide a portable, verifiable package of the research state so it can be moved between local runs and GitHub Actions without silently losing files or accepting corrupted data.

## Implemented
- A checksummed ZIP snapshot with a JSON manifest.
- Default inclusion of `data/historical/`, `data/reports/`, `data/database/`, and `dashboard/data/`.
- Per-file SHA-256, byte size, file count, total size, and UTC creation timestamp.
- Atomic archive creation and atomic per-file restore.
- Verification before restore; checksum and size mismatches fail closed.
- Restore path traversal protection.
- CLI to create, verify, and restore snapshots.
- Market-ingestion workflow packages the state and uploads it as a GitHub Actions artifact.

## Commands
Run from the repository root after installing the project (`pip install -e .`):

```bash
# Create a portable snapshot
python scripts/manage_snapshot.py create

# Verify the archive before using it
python scripts/manage_snapshot.py verify data/snapshots/research-state.zip

# Restore its files into the repository (existing files with the same paths are replaced)
python scripts/manage_snapshot.py restore data/snapshots/research-state.zip
```

A custom output path can be supplied to `create` with `--output`.

## Important persistence boundary
This build does **not** claim durable remote persistence. GitHub Actions artifacts are temporary workflow outputs subject to repository retention settings; they are useful for hand-off and recovery within that window, not a permanent database. A new GitHub-hosted runner starts with a clean checkout, so the workflow does not automatically recover the previous run's database or Parquet files.

The project remains at ₹0/month by not introducing a paid database or storage provider. The durable operating model for scheduled public dashboard updates is still a decision to make and test. Options have trade-offs:

1. A dedicated data branch in the same public repository: no additional hosting bill, but every update adds Git history/storage, needs workflow write permissions and concurrency protection, and exposes the generated research data publicly.
2. GitHub Releases: versioned downloadable archives, but requires release-write automation and lifecycle/size management; not a queryable database.
3. Actions artifacts: simplest hand-off, but temporary and retention-limited.
4. Local archive: durable only while the user keeps and backs it up.

No option has been silently selected as the permanent store in this build.

## Workflow behavior
The market ingestion workflow now builds the dashboard JSON from reports available in that run, creates a snapshot, and uploads the snapshot plus dashboard JSON as artifacts. It still does not fetch prior-run state. A dashboard built without technical/fundamental report files will correctly contain empty result sets rather than fabricated rows.

## Validation status
Unit tests cover round-trip restoration, checksum corruption detection, and traversal rejection. A live GitHub Actions run and a live Yahoo Finance end-to-end run are still required to validate provider availability, real dataset sizes, artifact handling, and actual persistence across separate runs.
