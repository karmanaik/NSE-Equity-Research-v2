# Technical Engine — Build 03

## What changed
- Added five transparent daily-bar strategy flags: momentum breakout, trend continuation, volatility-contraction breakout, relative-strength leader and reversal watch.
- Added Bollinger Band width percentile over a rolling 126-session window (minimum 63 observations).
- Added indicative risk references using the higher of a 2×ATR stop reference and the prior 20-session low, plus 2R/3R arithmetic targets.
- Reworked the composite score so missing components remain `null`. A total score and category are published only when all six weighted components are available (100% coverage).
- Added synthetic-data tests for score completeness, strategy flags and risk arithmetic.

## Strategy definitions (initial research rules)
- **Momentum breakout:** close above prior 20-session high; close > SMA50 > SMA200; RSI 55–75; ADX > 20; relative volume ≥ 1.5.
- **Trend continuation:** close above SMA200; SMA20 > SMA50; close within 3% of SMA20 or SMA50; relative volume ≤ 1.2. This is a pullback proxy, not a full pattern classifier.
- **Volatility contraction breakout:** Bollinger width percentile ≤ 20; close above prior 20-session high; relative volume ≥ 1.5.
- **Relative-strength leader:** price above SMA50 > SMA200; 63-session return beats the supplied benchmark return; 126-session return positive.
- **Reversal watch:** prior RSI below 35 and current RSI higher, with close at/above prior 20-session low. This deliberately simple proxy is not divergence detection.

## Risk-level interpretation
The reference entry is the latest close. The stop is the higher (tighter) of close − 2×ATR and prior 20-session low, provided it is positive and below close. Targets are arithmetic 2R and 3R levels. These are not live orders, do not account for gaps/slippage, and are not guaranteed execution levels. Position sizing is not generated in this build.

## Important limitations
- These rules are unvalidated research hypotheses, not approved trading signals.
- No historical event-driven backtest has been implemented yet.
- No slippage, brokerage, STT, GST, stamp duty, exchange charges, liquidity constraints or price-band simulation is applied.
- Daily OHLCV currently comes from yfinance with `auto_adjust=False`; raw and adjusted price semantics and split handling still require dedicated validation before production use.
- The universe remains the small seed CSV, not all NSE listings.
- A missing benchmark means relative-strength score is unavailable; the overall score is withheld rather than silently treating missing data as zero.
