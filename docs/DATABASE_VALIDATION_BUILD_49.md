# Build 49 — Database persistence fix and validation

## Fix

The Build 48 acceptance run found a DuckDB binder error in the daily OHLCV
upsert. The insert query previously used `CURRENT_TIMESTAMP` in the `SELECT`
projection and again in the `ON CONFLICT DO UPDATE` expression.

Build 49 now puts `retrieved_at` and `provider` into the incoming pandas frame
before registering it with DuckDB. Both the insert and conflict update use
those incoming values (`excluded.retrieved_at`, `excluded.provider`).

## Validate on Windows / Git Bash

Use Python 3.12 (or 3.11), not Python 3.13. First check installed interpreters:

```bash
py --list
```

If Python 3.12 is unavailable, install Python 3.12 from python.org, enable the
Python Launcher option, close and reopen Git Bash, then verify:

```bash
py -3.12 --version
```

Create a clean environment:

```bash
py -3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Run the checks:

```bash
python -m ruff check .
python -m pytest -q tests/test_database.py tests/test_market_store.py
python -m pytest -q
python -m compileall -q src scripts tests
```

## Expected acceptance

- Ruff: `All checks passed!`
- Both database test modules pass, with no exclusions.
- Full test suite passes.
- Compilation passes.

If `py -3.12` reports no suitable runtime, the environment setup has not
completed; do not run the following commands in the system Python 3.13
environment and treat that as a supported-runtime acceptance run.

The database tests use temporary local DuckDB files. They do not call Yahoo
Finance or consume the configured Yahoo request budget.
