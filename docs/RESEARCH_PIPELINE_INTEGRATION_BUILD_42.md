# Build 42 — End-to-End Research Pipeline Integration

## Purpose

Build 42 introduces a fail-closed offline integration audit across the technical research report, fundamental research report and static dashboard payload.

## What it checks

- Presence and parseability of stage run metadata.
- Presence and parseability of ticker-level CSV outputs.
- Required ticker column, blank ticker values and duplicate ticker identities.
- Fundamental report availability (peer-screen report preferred; standalone fundamental report is a supported fallback).
- Dashboard JSON parseability, supported schema version and technical/fundamental row sections.
- Both technical and fundamental datasets must be non-empty before the overall audit can return `PASS`.

## Run

```bash
python scripts/audit_research_pipeline.py
```

The report is written to `data/reports/research_pipeline_integrity_latest.json`. The command performs no network requests and consumes no Yahoo Finance budget. It exits with status 2 when the artifacts are missing, empty or inconsistent.

## Boundaries

This is an artifact integration check, not a live Yahoo ingestion, accounting, market-data correctness or strategy validation. Technical and fundamental outputs remain independent. Empty active-universe/report states are explicitly not considered successful end-to-end execution.
