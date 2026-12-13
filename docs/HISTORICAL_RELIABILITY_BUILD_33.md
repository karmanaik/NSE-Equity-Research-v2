# Build 33 — Historical data reliability and corporate-action review

## Purpose

Build 33 adds an offline audit for the stored Yahoo Finance daily histories. It
checks structural OHLCV integrity, data freshness, large daily price moves,
provider corporate-action rows, adjusted-price availability and possible
calendar gaps. It does not call Yahoo, reserve usage budget, change Parquet
files, or promote securities.

## Run

```bash
python scripts/audit_historical_reliability.py
```

For deterministic freshness checks:

```bash
python scripts/audit_historical_reliability.py --as-of 2025-01-31
```

Optional thresholds:

```bash
python scripts/audit_historical_reliability.py \
  --stale-after-days 7 \
  --suspicious-move-pct 40
```

The audit scans `data/historical/market/*.parquet` and writes a timestamped CSV
plus `data/reports/historical_reliability_latest.json`.

## Interpretation

- `PASS`: no structural issues or review flags were detected by these checks.
- `REVIEW_REQUIRED`: the history has no hard structural issue, but freshness,
  potential calendar gaps, large moves or adjusted-price availability need review.
- `BLOCKED`: a structural OHLC/date issue was detected.
- `NO_DATA` / `READ_ERROR`: no usable file data was available.

Potential calendar gaps are deliberately not labelled missing trading sessions.
A gap longer than four calendar days can contain an NSE holiday, special
session, or data omission. This project does not yet carry an authoritative
NSE trading calendar, so these gaps are review flags only.

Large daily moves are also review flags, not automatic errors. They may be
legitimate market moves or relate to splits, dividends, rights issues, or data
revisions. The audit lists Yahoo-provided dividend and split rows to support
review; it does not independently verify them against exchange announcements.

The existing raw OHLC fields remain unchanged. Adjusted OHLC is calculated in
memory as raw OHLC multiplied by `Adj Close / Close`; it is not written back to
the raw history. Yahoo adjusted prices and action fields are provider-supplied,
not exchange-certified. The adjusted factor can include dividend adjustments
and should not be described as a pure split-only adjustment.

## Limitations

- No official NSE holiday/session calendar.
- No independent corporate-action confirmation.
- No automatic back-adjustment of stored OHLC.
- No guarantee that Yahoo history is complete or point-in-time reproducible.
- A clean audit is not a guarantee of investment or backtest suitability.
