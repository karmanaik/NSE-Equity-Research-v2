# Build 25 — Portfolio Strategy Validation

## Purpose

Build 25 adds descriptive, predeclared validation for the shared-capital portfolio engine. It compares the five existing technical rule sets, evaluates sequential out-of-sample windows, describes returns across benchmark regimes, and tests fixed execution-stress scenarios.

## New module

`src/nse_equity_research/technical/portfolio_validation.py`

Functions:

- `build_strategy_signal_series`: creates close-of-day Boolean signals for each existing strategy using vectorised forms of the current rule thresholds. Relative-strength signals require a benchmark series.
- `compare_fixed_portfolio_strategies`: runs each named strategy independently with the same portfolio assumptions. It does not combine scores or choose a winner.
- `make_expanding_test_windows`: reserves an initial history period and creates sequential, non-overlapping test windows.
- `run_portfolio_walk_forward`: evaluates fixed, causally generated signals in each test window with capital reset per fold. The warm-up segment is not used to fit parameters.
- `classify_market_regime`: labels benchmark observations as bull, bear, sideways/transition, or unclassified using a rolling SMA and its prior slope.
- `summarize_returns_by_regime`: reports portfolio daily-return diagnostics by benchmark regime.

## Configuration

`config/portfolio_validation.yaml` defines:

- Four sequential test folds after a 50% history warm-up.
- Benchmark regime SMA window of 200 observations and slope lookback of 63 observations.
- Three predeclared execution stress scenarios: base, higher slippage, and stressed liquidity.
- The five existing strategy names.

These are fixed evaluation settings, not parameters to optimise against historical outcomes.

## Run

```bash
python scripts/run_portfolio_validation.py
```

The script downloads each ticker once from Yahoo Finance, calculates indicators, builds all five signal series, then reuses the data for portfolio comparisons, walk-forward folds, regime summaries, and stress scenarios. It reserves one run and 15 minutes through the existing monthly usage-budget gate before the first Yahoo request, then records actual runtime and success/failure. The run is manual; no new scheduled workflow is added.

## Outputs

`data/reports/portfolio_validation/`:

- `strategy_comparison.json`
- `walk_forward.json`
- `market_regime_analysis.json`
- `stress_sensitivity.csv`
- `signal_counts.json`
- `run_summary.json`

## Interpretation and limitations

- Strategy comparison is descriptive; no strategy is automatically ranked or selected.
- Fold capital resets independently. Fold returns are not a continuous live-equity curve.
- Signals must be generated causally from data available at the signal close. The included builder uses current and prior observations only.
- Regime labels are diagnostics, not an entry filter.
- Stress scenarios vary slippage and volume participation but do not fully model market impact, broker-specific charges, or taxes.
- The universe seed still contains five sample tickers; it is not exhaustive NSE coverage.
- Yahoo Finance is unofficial and may have incomplete, inconsistent, or revised data.
- Fundamental strategy point-in-time backtesting remains separate and blocked until reliable public-availability timestamps exist.
- Results are research diagnostics, not validated investment strategies.

## Resource limits

No additional scheduled workflow or data-provider calls are added. This script consumes one of the existing six monthly run allowances and reserves the existing 15-minute per-run runtime before it makes Yahoo requests. It does not have a separate allowance. The existing 90-minute monthly reservation cap, 100 MB snapshot ceiling, 250 MB persistence checkout ceiling, and 80% warning threshold remain unchanged. When run locally, its ledger update is local; it is shared with GitHub executions only when the same persisted `data/persistence/monthly_usage.json` is restored and published through the data-branch workflow. The GitHub integration is not yet verified against the user repository.
