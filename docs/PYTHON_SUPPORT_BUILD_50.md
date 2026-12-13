# Build 50 — Python 3.13 support and CI matrix

## Scope

Build 50 formally expands the supported interpreter range from Python 3.11/3.12
to Python 3.11, 3.12 and 3.13. Python 3.14 remains outside the supported range.

## Changes

- `pyproject.toml`: `requires-python` is now `>=3.11,<3.14`.
- GitHub Actions CI runs the full test suite, release-readiness audit and Ruff
  checks independently on Python 3.11, 3.12 and 3.13.
- Offline environment preflight accepts Python 3.13.
- Release-readiness audit interprets the expanded Python range correctly.
- README quick-start requirements updated.
- Added tests that explicitly accept Python 3.13 and reject Python 3.14.

The manually dispatched monthly research pipeline and persistence dry-run
workflows remain pinned to Python 3.12 for operational stability. CI is the
compatibility matrix and will expose cross-version failures before merge.

## Validation evidence

The user reported successful Build 49 validation on Python 3.13:
- Ruff: all checks passed.
- Database integration tests: 4 passed.
- Full test suite: 264 passed.

Build 50 changes still require GitHub Actions matrix confirmation on Python
3.11, 3.12 and 3.13. The successful Build 49 run is evidence for Python 3.13
compatibility before this metadata/CI change; it is not a substitute for the
Build 50 CI matrix result.

## Remaining acceptance blockers

- CI matrix must pass on Python 3.11, 3.12 and 3.13.
- Active approved universe remains empty.
- Live Yahoo Finance ingestion/provider availability/data correctness are not
  yet accepted.
- Fresh-runner persistence integration must be executed.
- Historical strategy performance and point-in-time/survivorship controls
  remain unproven.

No live Yahoo Finance requests were made and no usage budget was reserved.
