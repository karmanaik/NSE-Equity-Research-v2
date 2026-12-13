# Fundamental historical analysis — Build 13

Build 13 adds descriptive multi-year fundamental trend analysis using saved Yahoo
Finance snapshots and the project's per-ticker market-history Parquet files. It is
an analytical history layer, not a point-in-time backtesting engine.

## Included

- Annual revenue, EBITDA, PAT and EPS history.
- Revenue, PAT and EPS CAGR where positive endpoints and sufficient elapsed history exist.
- Gross, operating and net margin history, including standard deviation and range.
- ROE and ROA proxies using year-end equity/assets.
- Debt/equity, net debt, CFO/PAT and free-cash-flow trends.
- Separate statement-basis groups; unknown basis is never silently called consolidated or standalone.
- Observed dividend-event totals by calendar year from market Parquet files.
- Archived monthly provider P/E and P/B observations, with empirical observation percentiles only after at least 12 distinct months spanning at least 365 days.

## Run

After collecting fundamental snapshots and market history:

```bash
python scripts/analyse_fundamental_history.py
```

Outputs:

- `data/reports/fundamental_history.json` — full per-ticker time series and caveats.
- `data/reports/fundamental_history_summary.csv` — compact comparison view.

## Interpretation safeguards

1. Annual trends use the latest archived snapshot's available statement history. If Yahoo revises prior statements, earlier values may be overwritten; this is not revision-preserving history.
2. Yahoo Finance does not reliably provide statement publication/availability dates. Annual period-end dates are not publication dates, so these metrics must not be used as point-in-time backtest inputs.
3. ROE/ROA use year-end balance-sheet values as proxies, not average balance-sheet values.
4. Direction labels describe numeric movement; they do not imply that increasing or decreasing is necessarily favourable.
5. CAGR requires positive start/end values and can hide loss-making or negative intermediate periods.
6. Dividend event amounts are summed as supplied by Yahoo. No split-normalized per-share series is produced. Missing event years are not evidence of no dividend.
7. Archived P/E/P/B percentiles are percentiles of collected monthly provider snapshots, not reconstructed daily historical valuation percentiles. Sampling cadence and provider revisions may bias them.
8. Buybacks, governance and complete capital-allocation history remain unavailable unless a reliable source is added; the project remains Yahoo Finance-only.

All outputs are descriptive research observations, not investment recommendations.
