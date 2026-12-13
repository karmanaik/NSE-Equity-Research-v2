# Build 36 — Point-in-time research scope and issuer identity controls

## Objective

Make the historical universe limitations explicit and auditable. Build 36 does
not claim to solve survivorship bias. It creates timestamped observations of
the project's approved Yahoo subset and reports what those observations can
and cannot support.

## Current-universe snapshots

Run:

```bash
python scripts/capture_universe_snapshot.py
```

The command reads only the explicitly approved active universe and appends one
row per ticker to `data/persistence/universe_membership_snapshots.csv`. Each
capture has a unique snapshot ID, UTC timestamp, Yahoo ticker, company/sector
metadata, approval metadata and a scope label. It refuses an empty active
universe and duplicate tickers. It does not make provider requests, reserve
budget, or modify the active universe.

The CLI intentionally has no `--as-of` option. Captures are observations made
now; users must not backdate them to manufacture historical membership.

## Issuer identity crosswalk

`config/security_identity_crosswalk.csv` is a blank, tracked review ledger;
`config/security_identity_crosswalk_template.csv` is the template. Approved
rows require a ticker, stable issuer key, effective start date, relationship
type, reviewer, review timestamp and notes. Optional end dates must parse and
must not precede the start date.

The crosswalk is an audit aid only. No automatic alias merging, ticker
replacement, or price-history stitching is performed. A ticker change must not
be treated as proof that the issuer is the same without reviewed evidence.

## Scope audit

Run:

```bash
python scripts/audit_point_in_time_scope.py --start 2016-01-01 --end 2025-12-31
```

The report is written to `data/reports/point_in_time_scope_latest.json`.

Statuses:

- `NO_HISTORICAL_SNAPSHOTS`: no capture ledger exists.
- `CURRENT_UNIVERSE_RETROSPECTIVE`: snapshots exist, but none falls within the
  requested period. The backtest still uses today's approved subset.
- `SNAPSHOT_OBSERVATIONS_ONLY`: one or more captures fall within the period;
  they remain isolated observations, not proof of membership between captures.
- `SNAPSHOT_LEDGER_INVALID`: malformed or internally inconsistent snapshot
  ledger.

The report always sets `point_in_time_controlled=false` and
`survivorship_bias_controlled=false`. This is deliberate. The approved Yahoo
subset is not a complete NSE security master and contains no comprehensive
historical delisted-security universe.

## Backtest integration

`scripts/run_technical_backtest.py` and
`scripts/run_technical_validation.py` include the scope assessment in their
run summaries and write `research_scope.json` beside their other reports. The
assessment uses the observed research period and local snapshot/crosswalk files
only. It makes no additional Yahoo requests and does not change budget use.

The existing current-universe retrospective backtest may still run, but its
scope is disclosed. The report must not be described as survivorship-bias-free
or as a point-in-time NSE universe backtest.

## What is still required for stronger claims

1. A complete, independently sourced historical security master including
   delisted securities.
2. Effective-dated listing, delisting, ticker-change and issuer-identity
   records with reviewed provenance.
3. Point-in-time sector classifications and historical index/universe
   membership where relevant.
4. Fundamental publication/availability timestamps before using historical
   fundamentals in backtests.

These sources are not supplied by the current Yahoo-only data scope. No
external provider or scraping source is added in this build.

## Tests and limits

Synthetic tests cover snapshot capture, empty-universe refusal, duplicate
handling, ledger validation, point-in-time scope statuses, crosswalk review
requirements and invalid date ranges. No live Yahoo requests are needed. A
snapshot ledger is a record of this project's approved subset, not evidence of
all securities that traded on NSE at a historical date.
