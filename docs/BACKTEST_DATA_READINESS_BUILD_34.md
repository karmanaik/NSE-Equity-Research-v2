# Build 34 — Backtest data-integrity gate and bias disclosures

## Purpose

Build 34 adds a deterministic pre-backtest gate for price history. It runs after the Yahoo download and before indicator calculation, and records a readiness assessment for every active-universe ticker. The gate does not make network requests itself, change the monthly usage ledger, change the active universe, or modify downloaded price data.

## Readiness outcomes

- `READY`: required OHLCV structure and quality checks pass, history meets the configured minimum row threshold, latest bar is fresh, and expected Yahoo adjustment/action fields are present.
- `REVIEW_REQUIRED`: no structural hard failure was found, but history length, freshness, suspicious price movements, or provider adjustment/action fields require review. The current prototype continues for these rows; inspect `data_readiness.json` before interpreting results.
- `BLOCKED`: empty history, missing required OHLCV columns, duplicate or unordered timestamps, unparseable dates, invalid OHLCV structure, or a future-dated latest bar. These rows are excluded from that backtest run.

The default minimum is 252 rows and the freshness threshold is seven calendar days. They are configurable through the function interface and are not claims about an exchange-certified trading calendar.

## Bias and methodology disclosures

The report explicitly records remaining limitations: current approved-universe membership is not point-in-time historical membership; survivorship bias may remain; Yahoo data is unofficial; daily OHLC cannot resolve intraday ordering; historical fundamental publication timestamps are unavailable; and a clean data audit does not establish predictive validity or remove parameter-selection bias.

The gate does not claim to detect all look-ahead bias. The existing backtester defers close-generated signals to the next session's open and uses signal-session volume for participation sizing, but each strategy and feature still requires independent review.

## Run

The gate is invoked automatically by:

```bash
python scripts/run_technical_backtest.py
```

It writes `data/reports/backtests/data_readiness.json` alongside existing backtest reports. A `BLOCKED` ticker is skipped; `REVIEW_REQUIRED` is retained with explicit flags.

## Validation

Synthetic tests cover clean histories, short histories, duplicate timestamps, missing adjustment/action fields, immutability, and bias disclosures. Tests do not require Yahoo connectivity or a live provider call.

## Limitations

No point-in-time constituent database, authoritative NSE holiday calendar, exchange-certified corporate-action ledger, order-book data, or point-in-time fundamental database is introduced in this build. No live Yahoo request or strategy-performance conclusion is part of this milestone.
