# Build 37 — Fundamental temporal integrity and financial-period controls

Build 37 adds offline temporal diagnostics for archived Yahoo Finance fundamental snapshots. It does not add a new provider, infer filing dates, or enable historical fundamental backtesting.

## Audit archived statements

```bash
python scripts/audit_fundamental_temporal_integrity.py
python scripts/audit_fundamental_temporal_integrity.py --as-of 2026-12-12
```

The command reads `data/raw/fundamentals/*_fundamentals.json` and writes `data/reports/fundamental_temporal_integrity_latest.json`. It checks:

- Statement period end later than the retrieval timestamp (blocked).
- Missing retrieval timestamps (blocked).
- Missing public-availability timestamps (review required).
- Availability later than retrieval (review required).
- Duplicate facts within a single archived snapshot.
- Changed values for the same ticker/statement/metric/period across archived retrievals (possible revision/restatement; never silently chooses a version).
- Potentially missing annual or quarterly reporting periods.
- Stale latest statement period using configurable review thresholds (defaults: 550 days annual, 220 days quarterly).

The thresholds are conservative operational heuristics, not filing deadlines. Yahoo Finance may return a partial statement history; absence is therefore a review signal, not proof that an issuer failed to report.

## As-of fact filtering

`filter_facts_available_as_of(facts, as_of)` returns only facts with an explicit availability field (`fundamentals_available_at_utc`, `available_at_utc`, `published_at_utc`, or `availability_date`) that is no later than both retrieval time and the requested cutoff. Facts with missing availability are excluded. Retrieval time is never used as a proxy for public availability.

This is a guardrail utility, not evidence that Yahoo's availability timestamps are complete or authoritative. Current Yahoo snapshots generally do not provide reliable filing/publication timestamps, so the existing fundamental point-in-time backtest gate remains blocked.

## TTM calculation safeguards

`calculate_ttm_from_discrete_quarters(...)` sums exactly four consecutive quarterly observations only when their discrete-quarter convention is explicit:

- `period_basis == "quarterly_discrete_derived"`, or
- `quarterly_reporting_convention == "discrete_quarter"`.

Ordinary `period_basis == "quarterly"` is ambiguous and is rejected. The function does not mix annual and quarterly facts, convert cumulative YTD values implicitly, or fill missing quarters. The four period-end intervals must each be 70–115 days. This is a structural check, not an assertion that all issuers share the same fiscal calendar.

## Engine integration and limitations

Single-snapshot fundamental analysis now includes a `temporal_integrity` section. Its missing-availability warning is expected with current Yahoo data. Temporal hygiene, data freshness, and possible revision detection do not establish audited correctness, consolidated/standalone basis, or point-in-time availability. Fundamental backtesting remains unsupported until reliable public-availability timestamps and revision histories are independently established.

The audit is offline: zero Yahoo requests and zero usage-budget reservation.
