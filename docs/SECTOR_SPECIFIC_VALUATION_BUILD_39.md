# Build 39 — Sector-specific fundamental valuation frameworks

Build 39 adds a sector-aware valuation-method guidance layer to the fundamental engine. It classifies the company using the existing Yahoo sector/industry classification and returns generally relevant valuation lenses, metric applicability, observed metric statuses, specialist evidence requirements, available sector proxy coverage, and interpretation cautions.

## Frameworks

- **Banks:** P/B with sustainable ROE and asset-quality context; P/E as a secondary lens. EV/EBITDA and industrial FCF DCF are marked not applicable.
- **NBFCs:** P/B and ROE context, with funding mix, credit quality, capital adequacy and ALM evidence required for deeper work.
- **Insurance:** P/B and insurer-specific embedded-value analysis where reliable data exists; P/E is secondary. Premiums are not treated as ordinary industrial revenue.
- **IT services:** P/E and EV/EBITDA, with constant-currency growth, utilisation, attrition, deal wins and client concentration as specialist evidence needs.
- **Pharma:** P/E and EV/EBITDA, with regulatory, patent, product/geography and pipeline evidence. R&D intensity alone is not treated as pipeline value.
- **FMCG:** P/E and EV/EBITDA, with volume, market share, distribution, brand mix and commodity pass-through context.
- **Capital goods:** Cycle-aware EV/EBITDA and normalised P/E, with order book, inflow, execution and working-capital evidence.
- **Manufacturing:** Cycle-aware EV/EBITDA and normalised P/E; P/B may be relevant for asset-intensive businesses, with capacity, pricing, capex and plant-efficiency context.
- **General/unclassified:** Generic valuation lenses only; specialist classification is not inferred.

## Output and limitations

`analyse_fundamental_snapshot()` now includes `sector_valuation`. This is method guidance and evidence coverage, not a valuation calculation, target price, fair-value estimate, ranking, or recommendation. The framework does not automatically select peer groups, estimate cost of equity, calculate residual income, or infer missing specialist KPIs. Sector classification still depends on Yahoo metadata and can be incomplete or wrong. All missing fields remain missing.

No Yahoo requests are made and no usage budget is consumed by this build.
