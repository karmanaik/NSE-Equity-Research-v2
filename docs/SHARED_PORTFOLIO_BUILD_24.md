# Build 24 — Shared-capital multi-equity portfolio simulation

## Purpose

Build 23 combined independent ticker sleeves. Build 24 adds a separate event-driven
portfolio simulator where all ticker positions compete for one cash balance and
are constrained by shared portfolio limits.

## Run

```bash
python scripts/run_shared_portfolio_backtest.py
```

The script downloads the configured seed universe and Nifty 50 benchmark from
Yahoo Finance using `yfinance`. It writes outputs to
`data/reports/shared_portfolio/`:

- `trades.csv` — closed positions and net trade results.
- `equity_curve.csv` — daily cash, marked equity, gross exposure, drawdown and
  open-position count.
- `open_positions.csv` — positions not closed by the final observation.
- `metrics.json` — portfolio, trade, risk and benchmark metrics.
- `correlation_matrix.json` — pairwise daily-close return correlation matrix.
- `run_summary.json` — configuration, provider, failures and limitations.

## Portfolio constraints

Configured in `config/portfolio_rules.yaml`:

- Shared cash and affordability after entry costs.
- Per-trade risk budget as a fraction of current marked portfolio equity.
- Aggregate open stop-risk cap.
- Maximum number of simultaneous positions.
- Maximum exposure to one stock.
- Maximum exposure to one configured sector.
- Optional signal-session volume participation cap.
- Optional drawdown-based halt on new entries.

Candidates are ordered by descending configured `signal_strength` when supplied,
then ticker. The current runner does not supply signal strengths, so ties are
resolved alphabetically. This is deterministic but can create ordering bias;
add a predeclared strategy ranking before using a larger universe.

## Timing and accounting conventions

- Signals are read from the prior available ticker session and enter at the next
  available session open.
- Entry and exit slippage are applied to fill prices.
- If stop and target are both touched, stop is assumed first.
- Gap-through stops use the session open as the reference fill before slippage.
- Indian delivery costs are calculated on both entry and exit orders when the
  cost model is supplied.
- The input is expected to contain split-adjusted OHLC. Split events are not
  applied again. Dividend events are credited on ex-date for positions held
  before that session; dividend events must not be supplied for total-return-
  adjusted prices.
- Open positions at the final observation are marked to close, not forcibly
  liquidated. Their exit charges are therefore not included in final marked
  equity; open-position P&L is not equivalent to closed-trade realised P&L.
- Benchmark return and portfolio return are compared over the same aligned
  benchmark observation window.

## Limitations

This is a daily-bar research simulation, not a broker execution simulator. It
does not model order-book depth, market impact, taxes on realised capital gains,
portfolio-wide liquidation, dynamic rebalancing, covariance-based risk
optimisation, or corporate-action source certification. Sector caps depend on
manual ticker classification. Unmapped symbols share an `unknown` sector bucket
and can consequently constrain each other. The current seed universe has five
sample tickers and is not exhaustive NSE coverage. Yahoo Finance data and action
history may be incomplete or revised.

The simulator is not evidence of predictive performance. Use out-of-sample and
walk-forward validation before interpreting results. No strategy parameters
should be tuned solely to maximise historical returns.
