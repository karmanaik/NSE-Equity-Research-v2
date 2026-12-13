# Build 05 — Historical validation utilities

## Added

- OHLC structural validation: missing fields, duplicate/non-monotonic timestamps, non-finite/non-positive prices and candle consistency.
- Close-to-close buy-and-hold benchmark metrics.
- Strategy-vs-benchmark headline comparison helper.
- Chronological train/test split with independent capital resets and no random shuffling.
- Expanding-window walk-forward fold generator and independent test-fold execution with fixed predeclared parameters.
- Small, predeclared ATR/target sensitivity grid. This is a diagnostic grid, not an automatic optimiser.

## Important interpretation rules

1. Train/test split and walk-forward folds are chronological. Never shuffle time-series observations.
2. The test simulation is independent of the training simulation; no open position or accumulated equity is carried across the boundary.
3. Signals before the test window are disabled. The first possible test entry is the session after a signal on the first test date.
4. Benchmark and strategy comparisons are meaningful only when the date windows, price adjustment basis and dividend treatment are aligned.
5. The benchmark helper currently models close-to-close buy-and-hold and excludes dividends, taxes and costs. It is not a total-return index calculation.
6. The backtest currently uses a single position per symbol, daily OHLC and configured fee/slippage proxies. It is not a portfolio-level multi-stock simulator.
7. Sensitivity analysis must be reviewed for stability across neighbouring parameters and folds; do not select the single best historical parameter combination and call it predictive.
8. No results from this build establish profitability. The seed universe is only a small smoke-test set, not all NSE-listed equities.

## Still outstanding

- Verified historical NSE universe and delisted-symbol history.
- Split/dividend adjustment reconciliation and point-in-time corporate actions.
- Total-return benchmark data and realistic India-specific charges.
- Portfolio-level capital allocation, concurrent positions and liquidity constraints.
- Walk-forward execution of the full strategy with fold-level metrics and reporting.
- Out-of-sample validation on a sufficiently broad, survivorship-controlled universe.
