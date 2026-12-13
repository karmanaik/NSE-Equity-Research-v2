# Architecture decisions — initial version

## Project separation
This repository is independent. It does not import, call, or depend on any previous project.

## Data provider
All financial data acquisition is restricted to Yahoo Finance through `yfinance`. The project must not silently add alternate providers.

## Engines
Technical and fundamental engines are independent. They may share ticker metadata and storage abstractions, but must not share scoring formulas.

## Universe
The intended scope is all NSE-listed equities. The seed CSV is only a small test fixture. Full universe coverage is not yet implemented and cannot be inferred from the seed list.

## Identity
Yahoo ticker is a provider identifier, not a permanent company identifier. A future mapping layer should retain symbol changes and verification dates.

## Data quality
Missing, stale, empty, or inconsistent values must be represented explicitly. Do not coerce missing fundamental metrics to zero.

## Persistence
GitHub-hosted runners are ephemeral. Do not assume local files survive a workflow run. A persistence design must be implemented and tested before production scheduling.

## Public repository
Everything committed to this repository is public. Never commit secrets, private datasets, or sensitive information.


### Universe and ticker coverage (Build 09)

The project separates a supplied candidate list from verification results. Candidate discovery remains an unresolved coverage problem because the exclusive provider, Yahoo Finance, does not guarantee a complete NSE security master. Each candidate is checked for recent history plus provider metadata (`quoteType=EQUITY`, `currency=INR`, and an Indian exchange identifier). A passing check is labelled `yahoo_equity_verified`, not exchange-certified. Ticker changes are represented in `security_symbol_history`; no historical mapping is inferred without evidence.
