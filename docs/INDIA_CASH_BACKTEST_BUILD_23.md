# Build 23 — Indian cash-equity costs, corporate actions and portfolio diagnostics

## Purpose

Make the technical backtest more economically explicit for NSE cash-market
research. This remains a research simulator, not an execution engine or broker
contract-note calculator.

## Transaction cost model

Module: `nse_equity_research.technical.india_costs`.

The configurable `IndiaDeliveryCostModel` itemizes per-order:

- Brokerage (default ₹20/order; illustrative discount-broker assumption).
- STT: 0.1% on both buy and sell delivery sides.
- NSE cash-market transaction charge baseline: ₹3.22 per lakh per side.
- SEBI turnover fee: ₹10 per crore per side.
- Stamp duty: 0.015% on the buyer side.
- GST: 18% on brokerage, exchange transaction, SEBI and configured DP service fees.
- Optional sell-side DP charge (default zero; broker-specific).

Slippage remains a separate adverse execution-price adjustment. The legacy
`fee_bps_per_side` parameter remains available for older tests and validation
prototypes; the production technical backtest script uses the Indian charge
model configured in `config/india_cash_costs.yaml`.

### Rate provenance and caveats

- NSE levies page (checked 9 December 2026) reports 0.1% delivery STT on buyer
  and seller, ₹10/crore SEBI turnover fee, 0.015% delivery stamp duty on buyer,
  and 18% GST on broker services. STT rates shown are effective 1 April 2026:
  https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies
- NSE circular NSE/FA/61137 dated 14 March 2024 reports ₹3.22 per lakh each side
  for cash-market turnover up to its stated monthly member turnover tier, with
  lower incremental rates at higher tiers. Build 23 uses the ₹3.22 baseline as a
  flat simplification; confirm there is no later applicable revision:
  https://nsearchives.nseindia.com/content/circulars/FA61137.pdf
- Brokerage and DP charges are broker/account-specific. Brokerage is a visible
  configurable ₹20/order placeholder; DP is excluded by default.
- Components are rounded to paise in this estimate. Statutory/contract-note
  rounding, tiered exchange turnover calculation, capital-gains tax, market impact
  and all broker-specific fees are not fully replicated.

## Corporate actions and price basis

The backtest accepts an optional corporate-actions DataFrame with `ex_date`,
`action_type`, `cash_amount` and/or `split_ratio`.

- `split_adjusted` (default): no quantity or price adjustment is applied for split
events. This is the intended basis for Yahoo OHLC where historical prices are
already adjusted for splits. Do not apply a split twice.
- `unadjusted`: a split on ex-date changes the open position's share quantity and
  adjusts entry price, stop and target by the split ratio.
- `total_return_adjusted`: dividend cash is not credited because the price series
  already includes total-return adjustments; this avoids dividend double count.
- For `split_adjusted` and `unadjusted` inputs, a cash dividend is credited to an
  open position on the ex-date if the position was held through the prior close.

The Yahoo `Adj Close / Close` factor remains a provider-derived adjustment and
must not be confused with an exchange-certified corporate-action ledger.

## Liquidity and portfolio diagnostics

- Optional `max_participation_rate` caps entry quantity to that share of the
  signal-session volume, which is known before the next-session-open entry. The
  entry-session full-day volume is never used for sizing because it would create
  look-ahead bias. The default config uses 1%.
- This is only a volume participation ceiling; it does not model order-book depth,
  intraday execution, price impact or partial fills.
- `technical.portfolio.aggregate_independent_sleeves` combines ticker equity
  curves on a union date index and reports aggregate return, drawdown, gross
  exposure, peak/average exposure and annualised daily Sharpe where calculable.
- Each ticker remains an independent fixed-capital sleeve. The aggregator does
  not coordinate capital, prevent simultaneous aggregate exposure from exceeding
  total starting capital, or reallocate cash between symbols.

## Run

```bash
python scripts/run_technical_backtest.py
```

The script writes ticker trades, equity curves and metrics, plus:

- `data/reports/backtests/portfolio_metrics.json`
- `data/reports/backtests/portfolio_equity_curve.csv`

## Validation and limitations

- Synthetic tests cover cost itemisation, dividend credit, split-basis behaviour,
  dividend double-count avoidance, liquidity participation and sleeve aggregation.
- The Yahoo seed universe is still small and not exhaustive.
- Yahoo action history may be incomplete or revised; source data must be audited.
- No live Yahoo Finance download or GitHub Actions run was performed for this build.
- No strategy profitability or investment suitability is established.
