# Build 35 — Benchmark alignment and comparison methodology

## Purpose

Build 35 makes the technical validation benchmark comparison use identical observed sessions for the strategy and benchmark. The previous comparison could compare a strategy return over its own history with a benchmark return over a different date range. That can produce misleading excess-return figures when provider histories begin or end on different dates.

## Exact-session alignment

`align_benchmark_to_strategy()`:

- Reads the strategy's dated equity curve and the benchmark close series.
- Normalises timestamps to calendar dates for matching.
- Uses an exact inner join on observed dates only.
- Does not forward-fill, interpolate, or manufacture missing benchmark observations.
- Requires at least two common sessions.
- Rebases both series to 1.0 at the first common session.
- Returns aligned start/end dates, observation count, strategy return, benchmark return, and aligned excess return.
- Returns an explicit `UNAVAILABLE` status when the equity curve is absent/invalid, fewer than two dates overlap, or strategy equity is non-positive.

The aligned return is a common-period diagnostic. It may differ from the strategy headline return, which is measured from initial capital and its own full equity curve.

## Benchmark basis

The current default benchmark is Yahoo Finance `^NSEI` (Nifty 50 price index). This is a **price-only** benchmark, not a total-return index. Benchmark dividend income is therefore excluded. The comparison output states this limitation explicitly. A price-only index must not be described as a total-return benchmark.

The benchmark remains sourced from Yahoo Finance, subject to the project's provider limitations. The exact-date join improves period comparability but does not certify data accuracy, point-in-time constituent membership, investability, or benchmark methodology.

## Parameter-selection bias

The existing parameter sensitivity grid remains a predeclared diagnostic, not an optimiser. It must not be used to choose the best-performing combination on the same test period and then report that period as unbiased out-of-sample evidence. Any future tuning process must isolate parameter selection within training windows and reserve untouched evaluation data.

## Reports

`scripts/run_technical_validation.py` now writes aligned benchmark metrics into each ticker's `benchmark_comparison.json` and the universe summary. The summary includes alignment status, common observation count, and common date range. When exact overlap is insufficient, aligned excess return is null rather than estimated.

## Tests and limitations

Synthetic tests cover exact-date alignment, common-period rebasing, no forward filling, insufficient overlap, missing curves, and invalid schemas. No Yahoo request is made by these tests. The build does not introduce a total-return benchmark, historical constituent database, or point-in-time benchmark membership.
