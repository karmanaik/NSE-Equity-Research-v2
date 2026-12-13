# Build 14 — Peer-relative fundamental research

## Purpose

Build 14 compares companies only within a supplied peer universe. It does not create a
single cross-sector ranking and does not treat the locally saved Yahoo Finance
snapshots as a complete NSE security master.

## Peer-group selection

1. Use exact normalized `industry` labels when the group meets `minimum_peer_count`.
2. Otherwise use the normalized `sector` group when it meets the same minimum.
3. Otherwise mark the company `INSUFFICIENT_PEER_DATA`.

The minimum includes the company being evaluated. Yahoo Finance sector and industry
labels are provider classifications and may be missing, inconsistent, or too broad.

## Relative metrics

The initial metric set is intentionally limited:

- Growth: 3-year revenue and PAT CAGR.
- Profitability: ROE, operating margin and net margin.
- Balance sheet: debt/equity (lower is better).
- Valuation: trailing P/E and price/book (lower positive multiples are better).

Negative or zero P/E and P/B observations are excluded from peer percentiles because
they can represent losses or negative book equity rather than cheap valuation.
Negative debt/equity is also excluded rather than interpreted as low leverage.

Metric percentiles use within-group mid-ranks. Each available metric contributes
equally to its dimension; available dimensions contribute equally to the composite
peer score. The score is descriptive, not predictive. A score is withheld unless the
configured `minimum_peer_dimensions` are available. Peer rank is assigned only among
companies with a score and only inside the selected peer group; tied scores receive
average competition rank.

## Configurable filters

Edit `config/fundamental_screen.yaml`:

```yaml
minimum_peer_count: 5
minimum_peer_dimensions: 3
filters:
  revenue_cagr_3y:
    min: 0.05
  roe:
    min: 0.12
  debt_to_equity:
    max: 1.0
```

These are examples only, not universal sector thresholds. The default filter set is
empty. With no configured filters, status is `NO_FILTERS_CONFIGURED` and eligibility
is null (not automatically eligible). If a configured metric is missing, the filter
is `NOT_EVALUABLE` and fails closed. Invalid or contradictory bounds raise an error.

## Run

```bash
python scripts/run_fundamental_peer_screen.py
```

The script reads the latest saved `*_fundamentals.json` snapshot per ticker from
`data/raw/fundamentals/`, normalizes annual facts, and writes:

- `data/reports/fundamental_peer_screen.csv`
- `data/reports/fundamental_peer_screen.json`
- `data/reports/company_reports/<ticker>.json`

No new market-data provider is used. The script cannot generate reports for a company
without a locally available snapshot.

## Limitations

- Peer universe coverage depends on saved snapshots and is not proof of full NSE coverage.
- Provider classifications and accounting definitions may not be comparable.
- Statement publication dates and complete historical revisions are unavailable.
- Peer scores are relative rankings, not absolute quality scores or investment advice.
- No governance quality is inferred from missing governance data.
- Sector-specific peer metrics are still incomplete; the initial common metric set is
  not a substitute for specialist bank, NBFC or insurer analysis.
