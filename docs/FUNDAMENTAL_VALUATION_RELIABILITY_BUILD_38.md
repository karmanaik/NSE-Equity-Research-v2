# Build 38 — Fundamental valuation reliability and metric normalisation

## Purpose

Build 38 adds a separate reliability layer for common valuation multiples. It does not create an overall valuation grade, intrinsic-value target, or buy/sell signal. The existing valuation/DCF output remains available for continuity; the new `valuation_quality` object makes denominator validity, sector applicability, source provenance, unit/currency compatibility and coverage explicit.

## Controls

- P/E is withheld when the latest annual PAT is negative or zero. A positive provider P/E with no contradictory annual PAT remains labelled provider-reported and unverified; its trailing period is not independently confirmed.
- P/B is withheld when latest annual equity is negative or zero. A provider value without a usable annual equity fact remains explicitly unverified.
- EV/EBITDA is not applicable for financial-sector classifications. For other sectors it is withheld unless EBITDA is positive and provider-reported currency and unit-scale metadata explicitly match. Currency labels alone do not establish scale compatibility.
- No implicit INR/USD conversion, lakh/crore/million conversion, or statement scale assumption is made.
- EBITDA denominator selection prefers TTM only when a caller supplies a value with the explicit `four_discrete_consecutive_quarters` basis; otherwise it uses the annual value and labels it as annual fallback. This layer does not derive TTM itself.
- Coverage is the fraction of the three guarded multiples with a usable value. It is not a confidence score or quality grade.

## Output

`analyse_fundamental_snapshot()` now includes `valuation_quality` with per-metric `value`, `status`, `reason` and provenance, plus denominator selection, sector classification, compatibility checks and coverage. Existing `valuation` output is retained for backward compatibility; consumers should use `valuation_quality` to understand whether a displayed multiple is reliable enough for comparison.

## Limitations

Yahoo Finance may omit or inconsistently define fields. Provider-supplied multiples are not independently recalculated. Explicit unit metadata is not currently populated consistently by the ingestion adapter, so EV/EBITDA will commonly be withheld rather than presumed comparable. Sector labels may be missing or broad; classification is a conservative keyword heuristic, not a full issuer taxonomy. Annual PAT/equity are used as denominator sanity checks, not as proof that they match the provider's trailing-period calculation.

No Yahoo requests are made by this build. No monthly usage budget is consumed.
