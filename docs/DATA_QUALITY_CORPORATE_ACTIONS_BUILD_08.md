# Build 08 — Data quality and corporate-action handling

## Purpose

Build 08 adds a first-pass reliability layer around Yahoo Finance data. It deliberately keeps provider-adjusted analytical prices separate from raw OHLC values used as executable-price references.

## Price series

`common.corporate_actions.separate_price_series()` retains the source columns and adds:

- `open_raw`, `high_raw`, `low_raw`, `close_raw`
- `open_adjusted`, `high_adjusted`, `low_adjusted`, `close_adjusted`
- `adjustment_factor` (`Adj Close / Close`)
- `adj_close_adjusted`

The adjustment factor is applied consistently to OHLC for analytical comparisons. The original raw OHLC is not overwritten. If `Adj Close` is absent or invalid, the factor and adjusted OHLC remain null. Do not substitute raw prices silently.

**Interpretation:** Yahoo's adjusted close incorporates provider adjustment conventions and can reflect dividends as well as splits. It is useful for return/indicator continuity but is not an executable market price. Raw OHLC is retained for execution simulation. A proper event-by-event split ledger and total-return reconstruction still require independent validation.

## Corporate-action extraction

`extract_corporate_actions()` extracts non-zero `Dividends` and `Stock Splits` rows when present in the downloaded history frame. It records ticker, event date, action type, cash amount or split ratio, and provider.

Yahoo's returned action history is not guaranteed complete. The output is a provider-sourced event table, not an exchange-certified corporate-action master. Missing events must not be interpreted as proof that no action occurred.

## Quality diagnostics

`assess_price_quality()` checks required OHLCV columns, duplicate/non-ascending timestamps, missing/non-numeric values, non-positive prices, negative volume and invalid OHLC relationships. It returns a transparent issue list, a coarse grade and score.

`assess_fundamental_facts()` checks required fact columns, duplicate fact keys, missing values, publication-availability timestamps and currency availability. Duplicate keys are flagged as *possible revisions* because the current schema does not yet include a robust provider revision identifier.

Grades are diagnostic flags, not calibrated probabilities or certification. A grade A only means none of the implemented checks detected an issue.

## Limitations and next steps

- yfinance/Yahoo Finance remains unofficial and may revise or omit history.
- No exchange-certified security master or corporate-action source is used (by project design: Yahoo Finance only).
- Publication dates for fundamentals are generally unavailable; point-in-time fundamental backtesting remains blocked until reliable available-at dates exist.
- Raw and adjusted series must be aligned consistently before backtesting.
- Corporate-action effects on open positions in the backtester are not yet fully simulated (e.g. split-adjusted share quantity and dividend cash credits).
- Quality grades should be stored with each ingestion snapshot and displayed alongside screening results before production use.
