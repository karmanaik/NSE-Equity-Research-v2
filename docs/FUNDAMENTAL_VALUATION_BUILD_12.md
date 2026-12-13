# Fundamental valuation — Build 12

Build 12 adds a transparent valuation layer to the fundamental research engine. It
runs locally against saved Yahoo Finance snapshots and does not require another
network request.

## Included valuation outputs

- Provider trailing P/E and price/book when available.
- EV/EBITDA when enterprise value and positive annual EBITDA are available.
- Price/free-cash-flow when market capitalization and positive annual FCF are available.
- Three illustrative five-year FCF-based DCF scenarios: conservative, base and
  optimistic.
- Base/conservative/optimistic DCF value per share and margin of safety against the
  provider's current/regular-market/previous-close price, in that fallback order.
- A descriptive quality-versus-valuation matrix, only when both quality score and
  base-case margin of safety are available.

## Default DCF assumptions

| Scenario | FCF growth | Discount rate | Terminal growth |
|---|---:|---:|---:|
| Conservative | 4% | 13% | 3% |
| Base | 8% | 11% | 4% |
| Optimistic | 12% | 10% | 5% |

These are transparent illustrative assumptions, not forecasts. They are stored in
`config/valuation.yaml` and currently represented in code defaults. The DCF rejects
non-positive FCF, non-positive shares, and a discount rate that does not exceed
terminal growth.

## Critical interpretation limits

1. Yahoo Finance free cash flow is not guaranteed to be standardized FCFF. The
   simplified enterprise-value-style DCF subtracts net debt, but this treatment may
   be inconsistent with the provider's FCF definition. Treat the result as an
   exploratory sensitivity calculation, not a fair-value target.
2. No unit conversion is performed. FCF, net debt, market value and share count must
   be compatible in currency and scale. A unit mismatch can make per-share values
   meaningless; check source statements before interpreting them.
3. Provider share count and current price may not be synchronized with the latest
   annual statement. Share dilution, buybacks, splits and corporate actions can
   distort per-share comparisons.
4. DCF does not establish a margin of safety in the investment sense. Assumptions
   dominate results, and no validated calibration has been performed.
5. Historical valuation percentiles are deliberately `null`: they require aligned,
   point-in-time historical prices and financial facts with publication dates.
6. Sector-relative valuation is deliberately unavailable until comparable peer
   datasets and consistent sector-specific metrics are implemented.
7. P/E and P/B are provider-reported current ratios, not historical valuation
   percentiles. They may be unavailable or stale.
8. Quality-versus-valuation labels are descriptive research buckets, not buy/sell
   recommendations or trade signals.

## Run

First collect snapshots using `python scripts/run_fundamental_snapshot.py`, then run:

```bash
python scripts/analyse_fundamental_valuations.py
```

Outputs are written under the configured reports directory:

- `fundamental_valuation_screen.csv`
- `fundamental_valuation_screen.json`

The JSON retains per-company scenarios, missing-data reasons and limitations. The CSV
is a compact comparison view; it should not replace source-level inspection.

## Validation

Synthetic unit tests cover DCF arithmetic, invalid assumptions, missing inputs,
valuation multiples, margin-of-safety calculations and descriptive classification.
No live Yahoo Finance integration or real-company valuation has been validated as
part of this build.
