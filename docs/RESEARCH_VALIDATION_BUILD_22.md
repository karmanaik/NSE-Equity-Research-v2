# Build 22 — Research validation and backtest readiness

## Scope

Build 22 strengthens technical strategy diagnostics and adds an explicit gate for
fundamental point-in-time backtesting. It does not alter technical or fundamental
screening scores, recommend securities, or claim predictive validity.

## Technical engine changes

- Trade records now include initial risk in INR and net realised R-multiple.
- A next-session entry now depends on the signal-session ATR, not the entry-session
  ATR. This avoids silently dropping a valid signal when the next bar's ATR is
  unavailable even though the signal bar has the required ATR.
- Duplicate timestamps in price or signal indexes are rejected before simulation.
- Added predeclared transaction-cost sensitivity scenarios. Default scenarios are
  5/5, 10/10 and 20/20 basis points per side for fees/slippage. These are stress
  assumptions, not a complete estimate of Indian brokerage, STT, exchange charges,
  GST, stamp duty, SEBI charges, impact or liquidity costs.
- Added descriptive walk-forward fold stability summaries: median, positive-fold
  share, worst/best fold and trade counts. These are not a pass/fail profitability
  criterion and sparse folds remain unstable.

## Fundamental point-in-time readiness gate

New module: `nse_equity_research.fundamental.readiness`.

It checks for explicit public-availability timestamps, validates that availability
is not later than retrieval, and requires a minimum monthly history span per ticker.
It never substitutes retrieval time for public-availability time.

Run:

```bash
python scripts/run_validation_readiness_audit.py
```

Output:

`data/reports/fundamental_backtest_readiness.json`

The current Yahoo snapshot ingestion records `retrieved_at_utc` but does not
reliably record when each financial fact became public. Therefore, with existing
Yahoo snapshots the expected result is `BLOCKED_POINT_IN_TIME_DATA`. A timestamp
passing this audit is only eligibility for further review; source revisions,
filing provenance, survivorship-controlled universe membership and data-vintage
immutability must also be addressed before a defensible fundamental backtest.

## Price and corporate-action assumptions

The technical backtest still excludes dividend cash flows. The supplied Yahoo OHLC
history is used as the price series; the backtester requires consistently
split-adjusted OHLC and does not independently reconcile split events. The
validation report now states that dividends are excluded and cost stress values
are proxies. This remains a price-return research prototype, not a total-return
simulation.

## Validation

- Synthetic test suite: 115 passed (DuckDB integration test excluded because the
  DuckDB package is unavailable in the current build environment).
- Python compilation and dashboard JavaScript syntax checked.
- No live Yahoo Finance download or GitHub Actions run was performed.
- No strategy performance claim is made from synthetic fixtures.

## Next requirements

Before interpreting any backtest results, the project still needs verified Yahoo
history coverage, action-adjustment reconciliation, realistic Indian transaction
cost modelling, survivorship-controlled historical universe membership, liquidity
constraints and genuinely untouched out-of-sample evaluation.
