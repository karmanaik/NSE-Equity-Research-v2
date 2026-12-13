# Technical Backtest Engine — Build 04

## Scope

Build 04 adds a daily-bar, long-only, single-position-at-a-time event-driven backtest for the prototype 20-session breakout rule. It is intended for engineering validation and research iteration, not investment decisions.

## Execution contract

1. A signal is evaluated after session *t* closes.
2. Entry is attempted at session *t+1* open; no same-day close execution is assumed.
3. Initial stop is based on signal-session close minus `ATR multiple × ATR(14)`.
4. Target is entry price plus `target R multiple × initial per-share risk`.
5. Position quantity is the smaller of risk-budget quantity and capital-capped quantity.
6. Fee and slippage basis points are charged on both sides.
7. A gap through the stop exits at the open (with adverse slippage). A gap through target is conservatively credited at target (with adverse slippage).
8. If stop and target are both touched in one daily bar, stop is assumed first.
9. Positions are exited after the maximum holding period or at the end of the dataset.
10. Equity curve is marked to market using daily close while a position is open.

## Outputs

- Per-trade CSV with signal/entry/exit dates, prices, quantity, exit reason, gross P&L, fees, net P&L and net return.
- Daily marked-to-market equity curve.
- Summary metrics: trade count, win rate, average trade return, profit factor, expectancy, net profit, total return, max drawdown, average holding period, annualised daily Sharpe and Sortino (when calculable).

## Important limitations

- Daily OHLC does not reveal the intraday sequence. The stop-first rule is a conservative convention, not a reconstruction of actual execution.
- Dividends are excluded. Corporate-action and split adjustment consistency must be established before interpreting historical results.
- The current market-data path requests `auto_adjust=False`; this means the project must not assume all raw OHLC series are automatically split-adjusted. Verify Yahoo Finance's returned price basis and implement explicit adjustment handling before production backtests.
- Fees are configurable proxies, not a complete Indian brokerage, STT, exchange charge, GST, stamp duty and SEBI fee model.
- Liquidity, market impact, price bands, circuit limits, partial fills, delisted securities and historical universe membership are not modelled yet.
- The seed universe contains only a few tickers and is not a complete NSE universe.
- Results are not yet validated against a benchmark or independent execution data.

## Run

```bash
python scripts/run_technical_backtest.py
```

Outputs are written below `data/reports/backtests/` and are intentionally ignored by Git unless the project configuration is changed.

## Research gate before using results

Do not interpret performance until split/corporate-action treatment, point-in-time universe membership, realistic transaction costs, survivorship bias, parameter sensitivity, out-of-sample validation and benchmark comparison are implemented and reviewed.
