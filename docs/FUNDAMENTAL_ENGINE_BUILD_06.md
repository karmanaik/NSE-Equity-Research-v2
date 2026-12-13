# Fundamental Engine — Build 06

## Scope
Build 06 adds a first-pass fundamental research pipeline using only Yahoo Finance data accessed through `yfinance`. It is a prototype, not an investment-grade rating system.

## Pipeline
1. Fetch raw metadata and annual/quarterly statement snapshots.
2. Preserve raw snapshots under `data/raw/fundamentals/`.
3. Normalize statement rows into a long-form fact table with ticker, statement type, metric label, period end, value, currency, provider and retrieval timestamp.
4. Keep annual and quarterly facts separate. Do not infer discrete quarters from cumulative year-to-date values.
5. Calculate available annual growth, profitability, leverage, cash conversion and valuation metrics.
6. Calculate transparent component scores and suppress the overall score when fewer than five of seven dimensions are available.
7. Export a CSV screening table, normalized Parquet facts and JSON run report.

## Current metrics
- Revenue, PAT and EPS CAGR where enough annual periods exist.
- Gross, operating and net margins.
- ROE and ROA.
- Debt/equity, net debt, interest coverage and current ratio.
- CFO/PAT and free cash flow.
- Trailing P/E and price/book from Yahoo Finance metadata.

CAGR requires positive start/end values and sufficient elapsed time. Loss-making transitions and negative bases are not assigned a CAGR. Missing data stays null.

## Scoring prototype
Draft dimension weights are growth 20, profitability/efficiency 20, financial health 15, cash-flow quality 15, valuation 15, governance 10 and capital allocation 5. Scores are reweighted over observed dimensions for exploratory comparison only. An overall score is withheld unless at least five dimensions are present. Current governance and capital-allocation scores are intentionally unavailable, so many securities will correctly show `INSUFFICIENT_DATA`.

Generic leverage and cash-flow ratios are not scored for financial institutions. A proper bank/NBFC/insurance model still needs dedicated metrics such as NIM, GNPA/NNPA, credit cost, CASA, capital adequacy, VNB and persistency. Those are not inferred from generic industrial-company ratios.

## Critical limitations
- Yahoo Finance data can be incomplete, revised, inconsistently labelled or unavailable for a ticker.
- `yfinance` statement snapshots do not reliably expose the original public announcement/availability timestamp. Retrieval time is not the same as publication time. Therefore these facts cannot yet support point-in-time historical backtesting without look-ahead bias.
- Consolidated versus standalone basis is not consistently standardized in this prototype.
- Currency/unit normalization and statement taxonomy mapping need further validation.
- Historical valuation percentiles, DCF scenarios, shareholding, governance flags and sector-specific scoring are not implemented.
- Annual and quarterly statements are retained separately; no unsupported YTD-to-quarter conversion is performed.
- Scores are deterministic screening diagnostics, not recommendations or proof of business quality.

## Run
```bash
python scripts/run_fundamental_snapshot.py
python scripts/run_fundamental_analysis.py
```

The GitHub Actions workflow is manual only and uploads outputs as a 14-day artifact. It does not provide durable database persistence.
