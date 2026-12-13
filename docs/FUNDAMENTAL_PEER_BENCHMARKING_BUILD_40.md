# Build 40 — Fundamental Peer Benchmarking & Relative Valuation

## Scope
Adds a strict, caller-supplied peer valuation comparison API. It is deliberately separate from single-company fundamental snapshot analysis: no peer universe is silently fetched or inferred.

## Comparability gates
- Exact sector and industry labels are required; no sector fallback or nearest-peer substitution.
- Currency and consolidated/standalone statement-basis labels must match and be present.
- Retrieval timestamps must be timezone-aware and within the configured age window.
- The valuation basis for each multiple (for example TTM versus annual) must match.
- The subject company is excluded from its own peer set.
- Non-positive P/E and P/B values are not treated as cheap multiples. Missing or invalid values remain unavailable.

## Statistics
For each supported multiple, the output includes independent peer count, median, Q1, Q3, minimum, maximum and a descriptive percentile when at least five independent peers have valid values. IQR outliers are flagged but never silently removed. Below the minimum sample, comparison statistics are withheld.

## Supported multiples
`trailing_pe`, `price_to_book`, and `ev_to_ebitda`. EV/EBITDA still requires the caller to supply a compatible, correctly normalised value and an explicit matching valuation basis; sector-specific inapplicability and unit/currency verification remain the caller's responsibility and are reported as limitations.

## Interpretation safeguards
Peer distributions are descriptive, not intrinsic value, fair value, target prices, or buy/sell signals. A lower multiple is not automatically undervaluation. The supplied peer records are not the complete NSE universe. Yahoo Finance metadata and financials may be incomplete or inconsistent.

## Validation
Build 40 tests cover self-exclusion, minimum independent peer count, sector/industry, currency, statement basis, metric basis, non-positive multiples, stale/missing timestamps, and outlier retention.
