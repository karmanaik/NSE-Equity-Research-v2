# Build 21 — Research engine reliability and integrity audits

## Scope

Build 21 adds deterministic structural checks around the existing technical and
fundamental research calculations. It does not change strategy thresholds,
scoring weights, security selection, or valuation assumptions.

## Technical integrity checks

- Reuses OHLCV source-quality checks for missing/non-numeric values, invalid price
  ranges, negative volume, duplicate timestamps, and ordering.
- Checks RSI, ADX, +DI and -DI remain in the 0–100 range.
- Checks ATR, ATR percentage and relative volume are not negative.
- Checks Bollinger upper/middle/lower ordering.
- Attaches an `integrity_audit` object to each technical security result.

## Fundamental integrity checks

- Reuses normalized-fact quality checks for duplicate fact keys, missing values,
  unavailable publication dates and unavailable currency.
- Checks annual/quarterly period labels agree with statement-type labels.
- Checks selected profitability/return metrics for extreme values and all numeric
  output metrics for non-finite values.
- Attaches an `integrity_audit` object to each fundamental analysis result.
- The audit labels missing publication dates as a review condition. Yahoo Finance
  does not reliably expose the availability dates needed for point-in-time research.

## Ambiguous duplicate facts

The sector metric extractor previously selected the last duplicate matching fact.
It now withholds a metric when multiple distinct values exist for the same alias
and period. This avoids silently selecting a revision or mixed statement basis.
Identical duplicate values remain usable, while the existing fundamental metric
extractor already applies its own conflicting-duplicate rule.

## Reproducible local check

Run:

```bash
pip install -e .
python scripts/run_research_integrity_audit.py
pytest -q --ignore=tests/test_database.py
```

The fixture script uses synthetic data only and makes no Yahoo Finance requests.
Its fundamental fixture intentionally has no publication/availability date, so
its audit status is `REVIEW` rather than `PASS`. This is an expected limitation,
not a test failure.

## Validation boundary

- Synthetic integrity tests do not prove Yahoo Finance data correctness.
- Structural indicator invariants do not prove that indicators predict returns.
- Metric plausibility checks do not audit issuer accounts or accounting policies.
- Sector models remain partial descriptive coverage outputs, not validated
  sector-specific investment scores.
- Fundamental governance and capital-allocation dimensions remain unavailable.
- Point-in-time fundamental backtesting remains unsupported while reliable
  publication/availability timestamps are missing.
- Current universe remains a small seed list; exhaustive NSE coverage is not
  established.
- DuckDB integration tests require the DuckDB dependency and are not included in
  the current environment's test run.
