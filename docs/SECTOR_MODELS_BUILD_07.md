# Fundamental Sector Models — Build 07

## Purpose

Build 07 adds a sector-classification and sector-metric coverage layer to the fundamental engine. It does **not** claim to provide complete sector research or validated sector-specific investment scores.

## Models recognized

- Banks
- NBFCs and lending businesses
- Insurance
- IT services / software services
- Pharmaceuticals / biotechnology
- FMCG / consumer defensive
- Capital goods / engineering
- Other manufacturing
- General / unclassified

Classification uses Yahoo Finance `sector` and `industry` strings. It is a keyword-based prototype and may need manual review for ambiguous or incorrectly categorized issuers.

## Metrics currently attempted

| Model | Metrics attempted |
|---|---|
| Banks | ROE, ROA, NIM, loan-to-deposit, GNPA, NNPA, capital adequacy |
| NBFCs | ROE, ROA, NIM, GNPA, NNPA, capital adequacy |
| Insurance | ROE, ROA, premium-to-claims |
| IT services | ROE, ROA |
| Pharma | ROE, ROA, R&D-to-revenue |
| FMCG | ROE, ROA |
| Capital goods | ROE, ROA |
| Manufacturing | ROE, ROA |
| General | ROE, ROA |

Statement line-item aliases and selected `info` keys are best-effort only. Yahoo Finance may omit or define fields inconsistently. Every metric remains null unless a matching value is actually present.

## Explicitly not supplied / not validated

- Banks: CASA, credit cost, regulatory capital adequacy, GNPA/NNPA definitions and asset-quality trends.
- NBFCs: asset-liability maturity profile, credit cost, regulatory capital and detailed NPA schedules.
- Insurance: VNB margin, persistency, solvency and product/channel mix.
- IT services: deal wins, attrition, utilization and constant-currency growth.
- Pharma: regulatory observations, product/geography concentration and pipeline quality.
- FMCG: volume growth, market share, distribution reach and commodity pass-through.
- Capital goods: order inflow, order book, execution conversion and working-capital ageing.
- Manufacturing: capacity utilization, realized pricing and plant-level efficiency.

The output reports available fields, missing fields, coverage percentage and provider-data limitations. Missing values are never treated as zero, positive, or satisfactory.

## Output contract

`analyse_fundamental_snapshot()` now returns `sector_analysis` containing:

- `sector_model`
- `metrics`
- `relevant_metrics`
- `available_metrics`
- `missing_metrics`
- `coverage_pct`
- `unavailable_provider_data`
- `status` and an interpretation warning

This is a descriptive coverage layer only. It does not yet feed the general fundamental score. Sector-specific scoring should wait until reliable and sufficiently complete inputs can be sourced and validated.

## Validation

Synthetic unit tests cover sector classification, missing-data behavior, pharma R&D intensity, annual/quarterly separation and unknown-sector fallback. No live Yahoo Finance data test is claimed by this build.
