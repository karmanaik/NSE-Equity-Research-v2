# Build 41 — Fundamental snapshot schema and ingestion integrity

## Purpose

Build 41 adds an offline structural audit for archived Yahoo Finance fundamental
snapshot JSON. It checks the snapshot envelope, retrieval timestamp, provider
metadata, statement container shape, row fields, period-end parseability, numeric
finite values, duplicate fact keys, and provider error metadata.

## Engine integration

`analyse_fundamental_snapshot()` now emits `snapshot_integrity`. This is a separate
structural diagnostic and does not replace statement quality, accounting
consistency, or temporal-integrity checks.

## Offline audit

Run:

```bash
python scripts/audit_fundamental_snapshot_integrity.py
```

The script reads `data/raw/fundamentals/*_fundamentals.json` and writes
`data/reports/fundamental_snapshot_integrity_latest.json`. It makes no Yahoo
requests and consumes no monthly data budget.

## Status meanings

- `PASS`: no structural errors or warnings were detected.
- `REVIEW`: structure is readable but warnings require human interpretation.
- `INVALID`: one or more structural errors were detected.

Unknown consolidated/standalone basis is a warning, not a guessed value. A
retrieval timestamp is not a filing publication timestamp. A missing statement
value remains missing; the validator never imputes zero or edits source data.

## Limitations

This is a schema and provenance hygiene check, not a financial-statement audit,
issuer-quality assessment, provider completeness guarantee, or public-availability
verification. Passing validation does not make the data suitable for point-in-time
backtesting.
