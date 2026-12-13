# Technical engine prototype

This version calculates SMA(20/50/100/200), EMA(9/21), RSI(14), MACD(12,26,9), ATR(14), ADX(14), Bollinger Bands(20,2), relative volume(20), 21/63/126/252-session returns, and prior 20/55-session highs.

The first scoring implementation is a **prototype**, not a validated trading strategy. It uses the draft weight categories and deterministic threshold rules. Relative strength currently compares 63-session return with the Nifty 50 index (`^NSEI`); sector-relative strength is not implemented.

Important:
- At least 200 trading sessions are needed for the 200-day SMA.
- The score is not a buy/sell instruction.
- No backtest has been performed yet.
- Do not use the score for live trading or investment decisions until strategy definitions, costs, survivorship controls and out-of-sample validation are completed.
