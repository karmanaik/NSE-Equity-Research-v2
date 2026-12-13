# Build 09 — Yahoo Finance ticker universe audit

## Objective

Create an auditable distinction between (a) symbols supplied as candidates and (b) tickers for which Yahoo Finance currently returns usable market data and equity metadata.

## Verification rules

A candidate is labelled `yahoo_equity_verified` only when all checks pass:

1. Yahoo Finance returns non-empty daily history for the recent three-month test window.
2. Metadata is available.
3. `quoteType` is `EQUITY`.
4. `currency` is `INR`.
5. The exchange identifier is `NSI`, `NSE`, or a full name containing `National Stock Exchange`.

If history exists but metadata does not satisfy these conditions, the status is `history_only_or_metadata_inconclusive`. Otherwise it is `unverified`.

## What this does not prove

- It does not prove that the security is currently listed on NSE.
- It does not prove that a supplied ticker is the correct mapping for an exchange symbol.
- It does not discover all NSE-listed equities.
- It does not identify all delisted securities or historical symbol changes.
- It does not guarantee Yahoo's metadata is accurate or complete.

The audit denominator is the supplied candidate list, not the total NSE market. Therefore the coverage percentage is only the verified share of candidates. It must never be described as NSE market coverage.

## Run

```bash
python scripts/audit_yahoo_universe.py
```

Input: `config/yahoo_ticker_candidates.csv`.

Outputs:
- `data/processed/yahoo_universe_audit_<timestamp>.csv`
- `data/reports/yahoo_universe_coverage_<timestamp>.json`

Requests run sequentially with the configured pause. The audit retains errors and inconclusive metadata rather than silently dropping candidates.

## Next required work

A candidate source that is compatible with the Yahoo-only constraint still needs to be established. Until then, maintain an explicitly versioned candidate file and report its provenance. Do not label the product an all-NSE screener.
