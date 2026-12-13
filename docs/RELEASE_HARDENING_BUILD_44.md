# Build 44 — Release hardening and acceptance gates

Build 44 raises the package version to 0.31.0 and adds an offline release-readiness audit:

```bash
python scripts/audit_release_readiness.py
```

The audit checks required project/release files, the declared Python runtime range, package-version consistency, direct dependency coverage in `requirements.txt`, and the active-universe CSV schema. It writes `data/reports/release_readiness_latest.json`.

The report deliberately separates `static_status` from `acceptance_status`. A clean static audit is not a production acceptance result. Acceptance remains blocked while the runtime is outside Python 3.11/3.12, the active universe is empty, and live Yahoo ingestion, GitHub fresh-runner persistence, and historical strategy validation have not been demonstrated. The audit is offline, makes zero network requests, and reserves no usage budget.

## Acceptance work still required

1. Run tests in a supported Python 3.11 or 3.12 environment with all declared dependencies installed, including DuckDB and PyArrow integration tests.
2. Verify Yahoo access and a small explicitly budgeted candidate verification batch; keep candidates unpromoted until manual identity review passes.
3. Promote only approved securities and run the technical/fundamental pipeline against real snapshots.
4. Execute the synthetic GitHub Actions persistence workflow with explicit confirmation; verify restore on fresh runners and cleanup of its temporary branch.
5. Validate historical strategy results with documented data limitations, transaction costs, out-of-sample checks and no claims of survivorship-free performance.
6. Perform browser-based desktop/mobile dashboard QA against populated reports.

No live provider call, budget reservation, ticker promotion, remote branch creation or order placement is performed by Build 44.
