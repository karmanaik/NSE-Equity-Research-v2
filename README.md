# NSE Equity Research

An independent, deterministic research platform for Indian equities with separate technical and fundamental screening engines.

## Project decisions
- Exclusive data provider: Yahoo Finance via `yfinance`.
- Target universe: all NSE-listed equities, subject to Yahoo ticker availability.
- Public repository and public dashboard target.
- ₹0/month infrastructure target using GitHub Actions and static hosting.
- No broker integration, order placement or live trading.
- No AI/LLM-based stock selection.
- This project is independent and does not integrate with any previous repository.

## Current implementation status

### Included in this build
- Python package and configuration foundation.
- DuckDB initial schema.
- yfinance daily price history downloader.
- Technical indicator calculations: SMA, EMA, RSI, MACD, ATR, ADX, Bollinger Bands, relative volume and returns.
- Missingness-aware technical score and CSV report.
- Five transparent technical strategy flags and indicative ATR/swing-low risk references.
- Score coverage reporting; incomplete scores are withheld rather than treating missing components as zero.
- Fundamental statement and metadata snapshot ingestion.
- Fundamental fact normalization, annual metric calculations and missingness-aware prototype component scoring.
- Fundamental research outputs: normalized fact Parquet, screening CSV and JSON analysis report.
- Unit tests using synthetic price and statement data.
- Yahoo ticker candidate verification and coverage audit (Build 09); it reports candidate-list coverage only, not NSE completeness.
- GitHub Actions CI and manual yfinance smoke workflow.

### Current limitations and acceptance blockers
- The active research universe is intentionally empty until Yahoo identity checks and manual promotion are completed. The five seed candidates are not a complete or verified NSE universe.
- Yahoo Finance via `yfinance` is an unofficial provider interface. Coverage, historical completeness, statement quality and automated availability are not guaranteed.
- Technical strategies, fundamental scores, sector models, valuation frameworks and backtests are research prototypes; they are not validated investment strategies or fair-value recommendations.
- Fundamental publication timestamps and point-in-time historical fundamentals are not sufficiently reliable for a production point-in-time fundamental backtest.
- Real-data end-to-end acceptance, fresh-runner persistence acceptance, browser/mobile rendering tests and historical out-of-sample strategy validation remain pending.
- The public dashboard is static and read-only. It does not run Python or place orders; research execution is handled separately by GitHub Actions.

## Quick start

Python 3.11, 3.12 or 3.13:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
python scripts/initialise_database.py
pytest -q
```

Run the small yfinance connectivity test:

```bash
python scripts/run_yfinance_smoke_test.py
```

Run the technical prototype:

```bash
python scripts/run_technical_screen.py
```

Run fundamental statement snapshots:

```bash
python scripts/run_fundamental_snapshot.py
```

Run technical backtesting and validation diagnostics:

```bash
python scripts/run_technical_backtest.py
python scripts/run_technical_validation.py
```

Generated files are stored under `data/` and are excluded from Git.

See [`docs/TECHNICAL_ENGINE_BUILD_03.md`](docs/TECHNICAL_ENGINE_BUILD_03.md) for the current strategy definitions and risk-level assumptions.

## Data limitations

`yfinance` is an unofficial interface to Yahoo Finance. It does not guarantee complete NSE security coverage, complete historical financial statements, governance information or exchange-certified data. Coverage and data completeness must be reported explicitly. Missing data must remain null/unavailable, never be treated as zero or as evidence of quality.

The five-ticker CSV is a test fixture, not a full NSE universe. The project must not claim full-market screening until ticker coverage has been independently verified.

## Persistence warning

GitHub-hosted runners are ephemeral. DuckDB and Parquet files generated during a workflow do not persist automatically after the run. A tested persistence strategy must be implemented before daily automation is enabled.

## Disclaimer

Research and educational use only. Screening outputs are candidates for further investigation, not investment advice or executable trade instructions. Historical performance does not guarantee future results.


## Technical backtesting (Build 04)

A prototype daily-bar long-only backtester is available via `python scripts/run_technical_backtest.py`. It evaluates signals at the close and enters no earlier than the next session open, models ATR stops, R-multiple targets, gap handling, configurable fees/slippage and marked-to-market equity. Read `docs/TECHNICAL_BACKTEST_BUILD_04.md` before interpreting results. This is not investment-ready: corporate-action consistency, full Indian transaction costs, survivorship controls, point-in-time universe membership and out-of-sample validation remain open.


## Historical validation (Build 05)

Build 05 adds chronological holdout and expanding-window walk-forward diagnostics, a close-to-close Nifty 50 buy-and-hold comparison, OHLC structural checks and a predeclared ATR/target sensitivity grid. These utilities do not establish predictive validity. The current benchmark is price-only (not a total-return index), and strategy/benchmark windows and corporate-action treatment must be aligned before drawing conclusions. See [`docs/VALIDATION_BUILD_05.md`](docs/VALIDATION_BUILD_05.md).


## Fundamental research (Build 06)

Build 06 adds normalized annual/quarterly statement facts, available growth/profitability/health/cash-flow/valuation metrics and a transparent prototype scoring layer. The overall score is withheld when fewer than five of seven scoring dimensions are available. Governance and capital allocation remain unavailable; generic leverage/cash-flow scoring is suppressed for financial institutions. Publication-time fundamentals, sector models and point-in-time backtesting are not yet implemented. See [`docs/FUNDAMENTAL_ENGINE_BUILD_06.md`](docs/FUNDAMENTAL_ENGINE_BUILD_06.md).


## Build 07: sector-aware fundamental coverage

The fundamental analysis now classifies provider sector/industry metadata into prototype sector models and reports available/missing sector metrics. This is a coverage layer, not a validated sector-specific score. See `docs/SECTOR_MODELS_BUILD_07.md`.

## Build 08: data quality and corporate actions

Build 08 adds separate raw and Yahoo-adjusted OHLC columns, dividend/split event extraction, and data-quality diagnostics for market bars and normalized fundamental facts. Adjusted OHLC is derived using `Adj Close / Close`; raw OHLC remains untouched for execution-price references. Provider action history is not guaranteed complete, and fundamental publication/availability timestamps remain a known limitation. See [`docs/DATA_QUALITY_CORPORATE_ACTIONS_BUILD_08.md`](docs/DATA_QUALITY_CORPORATE_ACTIONS_BUILD_08.md).


## Build 09: Yahoo ticker universe audit

Build 09 adds a candidate-list audit that checks whether Yahoo Finance returns recent price history and metadata identifying an INR equity on the Indian exchange. Run it with `python scripts/audit_yahoo_universe.py`. Maintain candidate symbols in `config/yahoo_ticker_candidates.csv`; the file is deliberately a small seed, not a complete NSE list. The audit reports verified, inconclusive and unverified candidates, but cannot establish exchange listing status or universe completeness. Yahoo Finance search is not treated as a guaranteed exhaustive security master.

## Build 10: incremental market-data ingestion

Build 10 adds a retryable, sequential batch ingestion pipeline with incremental overlap windows, OHLCV validation/normalization, idempotent DuckDB upserts, per-ticker and run-level audit events, and JSON/CSV reports. Run locally with `python scripts/run_market_data_ingestion.py`. The manual GitHub Actions workflow uploads the DuckDB file and reports as a 30-day artifact. It does not automatically restore prior artifacts, so persistence across workflow runs remains unresolved; scheduled ingestion is intentionally disabled. The current seed file remains a small test universe, not all NSE-listed equities. See [`docs/MARKET_DATA_INGESTION_BUILD_10.md`](docs/MARKET_DATA_INGESTION_BUILD_10.md).


## Build 10 — resilient market-data ingestion

Build 10 adds a sequential Yahoo Finance ingestion pipeline for the **verified
candidate tickers supplied to the project**. It does not discover the complete NSE
listing universe.

Capabilities:

- Bounded exponential retry with jitter for provider/network exceptions.
- Empty incremental responses are treated as no-new-data, not retried as failures.
- Incremental fetches re-request a five-calendar-day overlap to capture recent
  revisions and then deduplicate by ticker and trading date.
- Stable normalized OHLCV, adjusted close, dividend and split columns.
- Per-ticker Parquet history written through a temporary file and atomic rename.
- DuckDB upserts for daily bars, per-ticker run records and run-level summaries.
- JSON run reports with counts, date ranges, quality grades and failures.
- Manual GitHub Actions workflow with 30-day artifact retention.

Run locally after installing dependencies and completing the Yahoo candidate audit:

```bash
python scripts/run_market_data_ingestion.py
```

GitHub Actions runners are ephemeral. The workflow uploads Parquet and DuckDB
outputs as downloadable artifacts; it does **not** provide durable cross-run storage
or automatically restore the previous database. A persistent storage strategy must
be selected before enabling unattended scheduled ingestion.

The initial history period defaults to five years. Yahoo Finance is an unofficial
source, and missing, delayed or revised data must be treated as a provider limitation.


## Build 11 — fundamental data reliability

Build 11 adds duplicate/conflicting-fact detection, explicit unknown consolidated/standalone basis, missing publication-availability reporting, a limited balance-sheet consistency diagnostic, and an opt-in cumulative-YTD-to-discrete-quarter conversion utility. Quarterly facts are never assumed to be cumulative: the conversion must be explicitly enabled by the caller when the source convention is established. Run `python scripts/audit_fundamental_snapshots.py` to audit saved snapshots. Quality grades measure observable data hygiene only, not issuer or investment quality. See [`docs/FUNDAMENTAL_DATA_RELIABILITY_BUILD_11.md`](docs/FUNDAMENTAL_DATA_RELIABILITY_BUILD_11.md).

## Build 12: fundamental valuation research

Build 12 adds provider-reported current valuation multiples (P/E, P/B, EV/EBITDA,
P/FCF where inputs exist), three illustrative FCF-based DCF scenarios, margin-of-safety
comparisons against the available provider price, and a descriptive quality-versus-
valuation matrix. Run `python scripts/analyse_fundamental_valuations.py` after
collecting snapshots. Historical valuation percentiles and peer-relative valuation
remain unavailable until point-in-time histories and comparable peer data exist.
DCF outputs are assumption-sensitive research illustrations, not price targets; unit
compatibility and Yahoo Finance FCF-definition limitations must be checked. See
`docs/FUNDAMENTAL_VALUATION_BUILD_12.md`.


## Build 13: historical fundamental analysis

Build 13 adds descriptive annual revenue, EBITDA, PAT, EPS, margin, ROE/ROA proxy,
leverage and cash-flow trend histories from saved fundamental snapshots. It keeps
statement-basis groups separate, summarizes observed dividend events from per-ticker
market Parquet files, and calculates P/E/P/B observation percentiles only when at
least 12 archived monthly observations span at least one year. Run
`python scripts/analyse_fundamental_history.py`. Outputs are
`fundamental_history.json` and `fundamental_history_summary.csv` under the configured
reports directory. These are not point-in-time backtests: Yahoo publication dates are
not reliably available, archived provider valuations may be revised, ROE/ROA use
year-end denominator proxies, and dividend events are not split-normalized. See
`docs/FUNDAMENTAL_HISTORY_BUILD_13.md`.

## Build 14: peer-relative fundamental research

Build 14 adds a peer-comparison and configurable fundamental screening layer.
Companies are grouped by exact industry where the configured minimum peer count is
available; otherwise, a sector-level group may be used if it also meets the minimum.
No cross-sector ranking is generated. Growth, profitability, balance-sheet and
valuation dimensions use within-group percentiles, and a composite peer score is
withheld unless at least three dimensions have adequate data coverage.

Configure optional thresholds in `config/fundamental_screen.yaml` and run:

```bash
python scripts/run_fundamental_peer_screen.py
```

Outputs include `fundamental_peer_screen.csv`, `fundamental_peer_screen.json`, and
one JSON research report per ticker under `data/reports/company_reports/`.
The default filter configuration is empty: no universal threshold is silently
imposed on every sector. With no filters configured, eligibility is null rather than
implicitly true. Missing configured filter inputs are marked `NOT_EVALUABLE` and do
not pass eligibility checks. Filter bounds are validated before use.

Limitations: peer universe is limited to locally archived Yahoo Finance snapshots;
Yahoo sector/industry classifications and accounting definitions may be inconsistent;
statement publication dates are unavailable; and peer scores are descriptive relative
rankings, not investment recommendations. See
`docs/FUNDAMENTAL_PEER_SCREEN_BUILD_14.md` for peer selection, scoring and limitations.

## Build 15: static research dashboard foundation

Build 15 adds a dependency-light, read-only static dashboard with separate Technical and Fundamental workspaces. The browser does not calculate scores or fetch market data; it displays only report outputs exported from the Python research engines. It supports search, filters, sorting, company detail panels and CSV export.

After generating technical/fundamental reports and installing the project in editable mode, build the dashboard payload and serve the static site locally:

```bash
python scripts/build_dashboard_data.py
python -m http.server 8000 --directory dashboard
```

Open `http://localhost:8000`. The dashboard payload is `dashboard/data/dashboard.json`. It starts with an explicit empty state until report files exist. No broker integration, order placement, combined technical/fundamental score or external JavaScript CDN is used. Public deployment remains deferred until cross-run data persistence is designed and tested. See [`docs/DASHBOARD_BUILD_15.md`](docs/DASHBOARD_BUILD_15.md).

## Build 16 — Snapshot integrity and persistence boundary

Build 16 adds a portable, SHA-256-verified snapshot format for historical market data, reports, DuckDB state, and dashboard JSON. Use `python scripts/manage_snapshot.py create`, `verify <archive>`, or `restore <archive>` to manage a snapshot. The market-ingestion GitHub Actions workflow now uploads a snapshot artifact for hand-off.

**Persistence caveat:** the Build 16 artifact workflow was an interim hand-off only. Build 17 supersedes it with a rolling `data` branch, a monthly usage ledger, and one consolidated budget-gated Yahoo pipeline. Remote persistence still requires a first successful GitHub Actions test. See `docs/PERSISTENCE_AND_BUDGET_BUILD_17.md`.

## Build 17 — monthly budget controls and rolling persistence

Build 17 adds a project-level monthly usage ledger and a budget-gated GitHub
Actions pipeline. Defaults are six pipeline runs/month, 90 reserved runtime
minutes/month, 15 minutes reserved/run, a 100 MB snapshot ceiling, and a 250 MB
persistence checkout ceiling. The scheduled run is weekly (Sunday 18:00 IST);
manual runs share the same limits. Inspect usage with
`python scripts/manage_usage_budget.py report`.

The workflow restores research state from a dedicated `data` branch, runs the
Yahoo-only ingestion pipeline, and publishes the latest state back to that
branch. The branch is a rolling snapshot (force-updated to one commit), not a
Git-based archive. Historical data must be retained within the Parquet/database
state. The first GitHub run is required to verify branch creation, write
permissions, restore/publish, and dashboard delivery. The project-level ledger
is not a live account billing meter and cannot measure Actions usage from other
repositories. See [`docs/PERSISTENCE_AND_BUDGET_BUILD_17.md`](docs/PERSISTENCE_AND_BUDGET_BUILD_17.md).

## Build 18 — Persistence recovery simulation

The default snapshot now includes processed data and the monthly usage ledger.
To validate recovery across isolated runner workspaces, run:

```bash
pip install -e .
python scripts/simulate_persistence.py
```

This performs a local three-workspace snapshot/restore simulation using synthetic
fixtures. It does not contact GitHub or Yahoo Finance. See
[`docs/PERSISTENCE_RECOVERY_BUILD_18.md`](docs/PERSISTENCE_RECOVERY_BUILD_18.md)
for the acceptance criteria and remaining remote verification steps.

## Git persistence dry run (Build 19)

Build 19 adds a local bare-Git-remote simulation for the `data` branch. It tests
push/clone/recovery across clean runner workspaces and verifies failure-safe
publication: a failed research run advances the monthly usage ledger without
replacing the last known-good datasets or dashboard.

Run `python scripts/simulate_git_persistence.py`. This is a local Git mechanics
test, not a live GitHub permission or Actions test. See
[`docs/GITHUB_PERSISTENCE_DRY_RUN_BUILD_19.md`](docs/GITHUB_PERSISTENCE_DRY_RUN_BUILD_19.md).


### Build 19 — Git persistence dry-run and budget boundary hardening

- Added a local bare-Git-remote simulation for two publish cycles, fresh-runner restores, and failed-run last-good-state protection.
- Monthly usage accounting now uses `Asia/Kolkata`, not UTC, so the monthly cap resets at midnight IST.
- Timezone-naive timestamps are rejected to prevent ambiguous month accounting.
- Added explicit tests for the default six-run monthly ceiling and the India month-boundary transition.
- This remains a local Git simulation: it does not authenticate to GitHub or validate repository permissions, Actions concurrency, or remote storage accounting.
- The 250 MB setting measures the persistence checkout size observed by the workflow; it is not a guarantee or measurement of GitHub's underlying remote object storage.

## Build 20 — GitHub persistence integration dry run

Build 20 adds a manually triggered, synthetic-only GitHub Actions workflow that
publishes a temporary branch, restores it on a fresh runner, publishes a
recovery receipt, and verifies that receipt on a second fresh runner. It never
uses Yahoo Finance or the production `data` branch. The workflow cleans up its
unique temporary branch after the test. Run it from the GitHub Actions tab.

The scheduled trigger for the production budgeted Yahoo pipeline is disabled
until this GitHub integration dry run passes. The production pipeline remains
manual-only. Note that the integration test itself consumes GitHub Actions
minutes, although it does not consume the six-run monthly Yahoo research
pipeline allowance. See
[`docs/GITHUB_PERSISTENCE_INTEGRATION_BUILD_20.md`](docs/GITHUB_PERSISTENCE_INTEGRATION_BUILD_20.md).

## Build 20 — Controlled GitHub persistence integration test

Build 20 adds a confirmation-gated, synthetic-only GitHub Actions test for real remote branch persistence across independent runners. It publishes a uniquely named temporary branch, verifies a 5 MiB test snapshot ceiling and run-specific marker, restores the snapshot on a fresh runner, publishes a recovery receipt, verifies that receipt on a third runner, and deletes only the verified temporary branch. It does not access Yahoo Finance or production research data. See `docs/GITHUB_PERSISTENCE_INTEGRATION_BUILD_20.md` for setup, permissions, execution steps, expected results, and limitations.

## Build 21 — Research reliability and integrity audits

Build 21 adds deterministic technical and fundamental integrity audits and
attaches their findings to each engine result. It also withholds sector metrics
when duplicate source facts conflict instead of selecting an arbitrary last row.
Run `python scripts/run_research_integrity_audit.py` for a synthetic-only check;
no Yahoo Finance requests are made. A `REVIEW` result for missing publication
availability dates is expected because the provider does not reliably expose
those dates. See [`docs/RESEARCH_RELIABILITY_BUILD_21.md`](docs/RESEARCH_RELIABILITY_BUILD_21.md).

## Build 22 — research validation and backtest readiness

Build 22 adds trade-level initial risk and realised R-multiples, fixes next-session
entry eligibility to use the signal-session ATR, rejects duplicate timestamps, adds
predeclared fee/slippage stress scenarios, and summarizes walk-forward fold
stability without declaring a strategy valid. It also adds a fundamental
point-in-time readiness gate. Run `python scripts/run_validation_readiness_audit.py`
to create `data/reports/fundamental_backtest_readiness.json`. With the current Yahoo
snapshot schema, the expected result is blocked because retrieval time is not the
same as public-availability time. See `docs/RESEARCH_VALIDATION_BUILD_22.md`.

## Build 23 — Indian cash-equity costs, corporate actions and sleeve portfolio diagnostics

Build 23 adds a configurable NSE cash-delivery cost model, dividend cash-flow
handling, split-basis controls, entry liquidity participation caps, and fixed-sleeve
portfolio aggregation. The technical backtest script now reads
`config/india_cash_costs.yaml`, extracts Yahoo dividend/split event rows, and
writes combined portfolio metrics and an equity curve when ticker backtests
complete.

The default Yahoo OHLC basis is `split_adjusted`: split ratios are not applied a
second time. Cash dividends are credited on the ex-date while a position is held.
For a `total_return_adjusted` price series, dividend cash credits are disabled to
avoid double counting. Explicit `unadjusted` inputs apply split ratios to open
positions on the ex-date.

The delivery cost baseline includes 0.1% STT on both sides, 0.015% buyer stamp
duty, SEBI turnover fee, NSE cash-market transaction charges, and 18% GST on
brokerage/exchange/SEBI/configured DP service fees. The ₹20/order brokerage is illustrative, not a
universal tariff; DP charges default to zero and must be configured from the
selected broker's tariff. Exchange charges use the NSE ₹3.22/lakh each-side
baseline in its 14 March 2024 circular; verify current circulars and member-tier
charges before relying on it. Contract-note rounding, capital-gains taxes, market
impact and full order-book liquidity are not modelled.

The 1% participation cap uses signal-session volume available before the
next-session-open entry; it is a simple participation constraint, not a market
impact model. Portfolio metrics combine fixed independent ticker sleeves on a
union date index. They do not share cash, coordinate simultaneous entries, or
reallocate capital between symbols. The ticker seed universe remains a small
sample and must not be treated as exhaustive NSE coverage.

Run `python scripts/run_technical_backtest.py` to use the India delivery cost
model. Output includes `portfolio_metrics.json` and
`portfolio_equity_curve.csv` under `data/reports/backtests/` when at least one
symbol succeeds. Synthetic validation is available through `pytest`; no live
Yahoo or GitHub execution is implied by the test suite.


## Build 24 — Shared-capital portfolio simulation

Build 24 adds `technical/portfolio_simulation.py`, a distinct multi-stock engine
that coordinates all positions against one cash balance. It supports per-trade
risk budgets, aggregate open-risk limits, maximum positions, single-stock and
sector exposure caps, cash affordability, optional signal-session volume
participation, a portfolio drawdown entry halt, dividend credits, open-position
marking, benchmark alignment over the same comparison window, and pairwise correlation diagnostics.

Configure `config/portfolio_rules.yaml` and run:

```bash
python scripts/run_shared_portfolio_backtest.py
```

Outputs are written to `data/reports/shared_portfolio/`. This is separate from
the existing independent-sleeve backtest. The default universe remains the
five-ticker seed list, not the full NSE universe. The simulator expects
split-adjusted OHLC and does not apply split ratios a second time. Benchmark and
portfolio returns are compared over the same aligned benchmark window. It does not
model capital-gains tax, portfolio-wide forced liquidation, market impact, or
a covariance optimizer. Sector classification must be reviewed as the
universe expands.

## Build 25 — fixed-strategy portfolio validation

Build 25 adds a predeclared validation layer for the shared-capital portfolio
engine. It compares the five existing technical strategies independently,
creates sequential non-overlapping out-of-sample test windows, summarizes
returns across benchmark-defined market regimes, and runs fixed slippage and
liquidity stress scenarios. It does not optimise parameters, rank a winning
strategy, or merge the separate technical and fundamental engines.

Run `python scripts/run_portfolio_validation.py`. The script downloads each
symbol once from Yahoo Finance, then reuses the data across all strategy tests.
It **uses the same six-run/90-minute project budget gate** as the main Yahoo
pipeline; it is not an unmetered extra download path. If the monthly budget is
exhausted, it stops before making Yahoo requests. Local runs update the local
ledger; cross-run sharing with GitHub depends on restoring and publishing the
same ledger through the data branch. Outputs are
written to `data/reports/portfolio_validation/`. See
[`docs/PORTFOLIO_VALIDATION_BUILD_25.md`](docs/PORTFOLIO_VALIDATION_BUILD_25.md).

Walk-forward folds reset capital independently and are descriptive stability
diagnostics. Regime labels are not trading filters. The current five-ticker
seed is not exhaustive NSE coverage, Yahoo data is unofficial, and fundamental
point-in-time backtesting remains blocked without reliable public-availability
timestamps. Results are not validated investment strategies.

## Build 26 — Yahoo candidate discovery and coverage audit

Build 26 adds bounded Yahoo Finance India equity screener discovery. Run
`python scripts/discover_yahoo_universe.py` to write a timestamped candidate file;
use `--promote` only when you want to append those candidates to the configured
candidate CSV. The default discovery is limited to two pages of up to 250 Yahoo
results, filters to `.NS` equity symbols, and consumes one reservation from the
existing six-run monthly budget. It is not a full NSE security master and does not
automatically make new candidates eligible for ingestion.

Run `python scripts/run_universe_coverage_audit.py` to inspect locally stored
Parquet history for the supplied candidate list. It reports per-ticker history
availability and basic OHLC integrity, but does not infer exchange-session
completeness without an exchange calendar. See
[`docs/UNIVERSE_EXPANSION_BUILD_26.md`](docs/UNIVERSE_EXPANSION_BUILD_26.md).


## Build 27 — rotating Yahoo verification queue and universe readiness

Build 27 adds a persistent verification registry and a bounded queue for
Yahoo ticker candidates. Run `python scripts/run_universe_verification_queue.py
--dry-run` to preview the next due batch without Yahoo requests or budget use.
Run the same script without `--dry-run` to verify the batch; it reserves one
run through the existing six-run/90-minute monthly project budget before making
Yahoo requests. The default batch is 20 tickers, requests are sequential and
paced, and the configured maximum is 100. Verified symbols are refreshed every
30 days, inconclusive symbols every 7 days, unverified symbols every 3 days,
and provider errors after 1 day.

The registry is saved to `data/persistence/universe_verification_registry.csv`.
Run `python scripts/build_universe_readiness_report.py` to create local
verification, sector metadata, possible alias/name-change, and historical
coverage summaries without calling Yahoo or consuming a monthly run. Name
matching and sector classification are heuristic review aids; no ticker is
automatically merged or excluded. Yahoo data absence does not prove a security
is delisted. The five seed candidates remain the only candidates in the current
workspace until discovery and verification are actually run. See
[`docs/UNIVERSE_VERIFICATION_BUILD_27.md`](docs/UNIVERSE_VERIFICATION_BUILD_27.md).

## Build 28 — controlled candidate promotion

Build 28 creates a strict separation between Yahoo candidates and the production
research universe. Yahoo-verified candidates receive a bounded two-year
pre-promotion history capture during the same monthly-budgeted verification
run. That history is stored locally as Parquet and is not inserted into DuckDB
or the active universe. Run `python scripts/run_universe_coverage_audit.py` to
measure minimum observations, freshness, duplicate dates and OHLC quality.

Prepare a human-review template with
`python scripts/manage_universe_promotion.py --prepare-review`, complete
`config/universe_manual_reviews.csv`, then run
`python scripts/manage_universe_promotion.py` to inspect the eligibility
report. A candidate must pass Yahoo equity/INR/exchange metadata, historical
coverage and quality, sector/industry mapping, issuer identity review,
sector/industry review, alias/name-change review, and an explicit acknowledgement
that Yahoo-only data does not certify current NSE listing status.

Promotion is a separate explicit action. Select exact tickers and provide the
confirmation phrase, reviewer and notes using `--promote`; successful approvals
are written to `config/universe_active.csv`. Commit that file and the completed
`config/universe_manual_reviews.csv` to the application branch. A GitHub
candidate-verification run also persists a copy of the blank review template at
`data/reports/universe_manual_review_template_latest.csv`. Production ingestion,
screening and backtesting now read only this
active file. The original `universe_seed.csv` is retained for smoke testing and
is not the production universe. An empty active universe intentionally blocks
research execution rather than silently using unverified seed candidates.

The GitHub workflow offers `candidate_verification` and `research_pipeline`
manual modes. Both share the six-run/90-minute monthly budget. Candidate mode
verifies a bounded batch and prepares review artifacts; research mode checks
that at least one explicitly approved ticker exists before it reserves budget
or makes Yahoo requests. See
[`docs/UNIVERSE_PROMOTION_BUILD_28.md`](docs/UNIVERSE_PROMOTION_BUILD_28.md).

## Build 29 — Candidate batch control

Run `python scripts/build_candidate_batch_report.py` to create an offline consolidated candidate status report at `data/reports/candidate_batch_status_latest.csv` and `.json`. It joins candidate, Yahoo verification registry, history capture, historical quality audit, and active-universe artifacts to show blockers and the next operational action. It makes **zero Yahoo requests**, consumes **zero usage budget**, and never promotes candidates. A Parquet file's existence is not treated as proof of data quality. See `docs/CANDIDATE_BATCH_CONTROL_BUILD_29.md`.


## Build 30 — Budget-aware candidate verification planning

Run `python scripts/prepare_candidate_verification.py --batch-size 5` to prepare a non-mutating plan for the next due Yahoo candidate batch. The plan checks the current monthly ledger and persistence-directory size against the existing project limits, lists the due tickers and their expected work, and identifies budget blockers or warning thresholds. It writes `data/reports/candidate_verification_plan_latest.json`. It makes **zero Yahoo requests**, reserves **zero budget**, changes **no registry/history files**, and never promotes securities. An eligible plan is not an execution approval or a guarantee that Yahoo will return usable data; actual execution must still use the existing budgeted verification queue. See `docs/CANDIDATE_VERIFICATION_PLANNING_BUILD_30.md`.

## Build 31 — Provider dependency preflight

The rotating Yahoo candidate-verification command now checks for the `yfinance` dependency before reserving monthly usage budget. Missing dependencies produce an actionable installation error without consuming a run. Provider/history errors now mark the execution as failed in the usage ledger. In GitHub Actions, select `candidate_verification` to run the rotating candidate queue; `research_pipeline` no longer performs an additional candidate batch. See `docs/BUILD_31_PROVIDER_PREFLIGHT.md` for execution instructions.

## Build 32 — Offline environment preflight and run-readiness gate

Run `python scripts/run_environment_preflight.py --mode candidate_verification` to validate the Python runtime, required packages, `yfinance` import, YAML configuration, candidate/active-universe CSV structure and readable usage-budget state before a monthly run is reserved. Use `--mode research_pipeline` to additionally require a populated active universe. The check is read-only: it makes **zero Yahoo/network requests**, reserves **zero budget**, and does not modify registry, history or universe files. GitHub Actions runs this gate after dependency installation and before its monthly budget reservation. A successful environment check does not prove Yahoo is reachable or certify any ticker. See `docs/ENVIRONMENT_PREFLIGHT_BUILD_32.md`.

## Build 33 — Historical data reliability and corporate-action review

Run `python scripts/audit_historical_reliability.py` to audit stored daily
Parquet histories offline. The report checks OHLCV integrity, latest-bar
freshness, large daily price moves, Yahoo dividend/split action rows, adjusted
price availability, and potential calendar gaps. It writes a timestamped CSV
and `data/reports/historical_reliability_latest.json`. Use `--as-of YYYY-MM-DD`
for deterministic freshness checks. Potential calendar gaps are review flags,
not confirmed missing sessions, because an authoritative NSE trading calendar
is not included. Adjusted OHLC is calculated in memory and raw OHLC is never
overwritten. Yahoo action and adjustment data are not exchange-certified.
The audit makes **zero Yahoo requests**, reserves **zero budget**, and does not
modify stored history or the active universe. See
[`docs/HISTORICAL_RELIABILITY_BUILD_33.md`](docs/HISTORICAL_RELIABILITY_BUILD_33.md).


## Build 34 — Backtest data-integrity gate and bias disclosures

The technical backtest now assesses downloaded OHLCV history before indicator calculation. Structural failures (for example, missing required OHLCV columns, duplicate timestamps, invalid OHLCV relationships, or future-dated bars) block that ticker's backtest. Short history, stale data, large daily moves, or missing Yahoo adjustment/action fields are flagged as `REVIEW_REQUIRED` and retained with warnings. The report is written to `data/reports/backtests/data_readiness.json`. The gate does not make provider requests, modify source prices, reserve budget, or certify historical universe membership. Survivorship, point-in-time universe, provider-data, intraday-ordering, and parameter-selection limitations remain. See `docs/BACKTEST_DATA_READINESS_BUILD_34.md`.

## Build 35 — Benchmark alignment and comparison methodology

Technical validation now compares the strategy and Nifty 50 benchmark on exact common observed sessions. Both series are rebased at the first common date; no benchmark forward-fill or interpolation is performed. The output records alignment status, common observation count, and date range. If fewer than two sessions overlap, aligned excess return is unavailable rather than guessed. The benchmark is Yahoo `^NSEI` price-only data, not a total-return index, so benchmark dividends are excluded. Parameter sensitivity remains a predeclared diagnostic grid, not an optimiser; choosing parameters after inspecting test outcomes creates selection bias. See [`docs/BACKTEST_BENCHMARK_ALIGNMENT_BUILD_35.md`](docs/BACKTEST_BENCHMARK_ALIGNMENT_BUILD_35.md).


## Build 36 — Point-in-time research scope and issuer identity controls

Build 36 adds explicit historical-universe scope reporting. Run
`python scripts/capture_universe_snapshot.py` to append a UTC-dated observation
of the currently approved Yahoo subset to
`data/persistence/universe_membership_snapshots.csv`. The command requires a
non-empty approved active universe and does not allow CLI backdating. Snapshots
record only the approved tickers present at capture time; they do not establish
complete NSE membership, delisted-security coverage, or membership between
captures. The snapshot ledger is a point-observation history, not a historical
security master.

Run `python scripts/audit_point_in_time_scope.py --start YYYY-MM-DD --end
YYYY-MM-DD` to audit the snapshot ledger and the optional effective-dated issuer
identity crosswalk at `config/security_identity_crosswalk.csv`. The crosswalk
template is `config/security_identity_crosswalk_template.csv`. Identity links
require manual review, effective dates, reviewer, review timestamp and notes.
No automatic ticker alias merging or historical price stitching is performed.

Technical backtest and validation reports now include `research_scope.json`.
Possible statuses are `NO_HISTORICAL_SNAPSHOTS`,
`CURRENT_UNIVERSE_RETROSPECTIVE`, `SNAPSHOT_OBSERVATIONS_ONLY`, and
`SNAPSHOT_LEDGER_INVALID`. None represents full point-in-time or survivorship
control: `point_in_time_controlled` and `survivorship_bias_controlled` remain
false because this Yahoo-only project lacks a complete historical NSE security
master, delisted-security records, and reliable point-in-time issuer/sector
classification. Fundamental point-in-time backtesting remains unsupported
without publication/availability timestamps. These controls make limitations
visible; they do not remove them. See
[`docs/POINT_IN_TIME_SCOPE_BUILD_36.md`](docs/POINT_IN_TIME_SCOPE_BUILD_36.md).


## Build 37 — Fundamental temporal integrity and financial-period controls

Run `python scripts/audit_fundamental_temporal_integrity.py` to audit archived fundamental snapshots for period-end chronology, missing/invalid public-availability timestamps, duplicate facts within a snapshot, possible changed/revised facts across archived retrievals, reporting-period gaps, and stale statement periods. Use `--as-of YYYY-MM-DD` for deterministic staleness checks. Defaults are 550 days for annual statements and 220 days for quarterly statements; these are review heuristics, not filing deadlines. The report is written to `data/reports/fundamental_temporal_integrity_latest.json`.

The fundamental engine now includes a `temporal_integrity` section. `filter_facts_available_as_of()` requires explicit public-availability timestamps and never substitutes retrieval time. `calculate_ttm_from_discrete_quarters()` requires four consecutive quarters with an explicitly discrete reporting convention; ambiguous/YTD values are withheld. Annual and quarterly facts are never mixed. These controls do not establish authoritative filing availability or enable point-in-time fundamental backtesting. The audit makes **zero Yahoo requests** and reserves **zero usage budget**. See [`docs/FUNDAMENTAL_TEMPORAL_INTEGRITY_BUILD_37.md`](docs/FUNDAMENTAL_TEMPORAL_INTEGRITY_BUILD_37.md).


## Build 38 — Fundamental valuation reliability and metric normalisation

The fundamental engine now emits a separate `valuation_quality` assessment for P/E, P/B and EV/EBITDA. Negative/zero earnings and book equity are not treated as cheap valuations; EV/EBITDA is withheld for financial institutions and when currency/unit-scale compatibility is unverified. TTM EBITDA is selected only with an explicit four-discrete-quarter basis; otherwise annual EBITDA is labelled as the fallback. Coverage reports how many of the three guarded multiples are usable; it is not a confidence score. Existing `valuation` output is retained for backward compatibility. See [`docs/FUNDAMENTAL_VALUATION_RELIABILITY_BUILD_38.md`](docs/FUNDAMENTAL_VALUATION_RELIABILITY_BUILD_38.md).


## Build 39 — Sector-specific fundamental valuation frameworks

The fundamental engine now emits `sector_valuation`, a sector-aware map of generally relevant valuation lenses, metric applicability, observed multiple statuses, specialist evidence requirements, available sector proxy coverage and interpretation cautions. It differentiates banks, NBFCs, insurance, IT services, pharma, FMCG, capital goods and manufacturing. Financial-sector EV/EBITDA and industrial FCF-DCF approaches are marked not applicable where appropriate. The framework is method guidance only: it does not calculate fair value, target prices, cost of equity, residual income or peer-relative rankings. Yahoo sector/industry labels remain unverified provider metadata. See [`docs/SECTOR_SPECIFIC_VALUATION_BUILD_39.md`](docs/SECTOR_SPECIFIC_VALUATION_BUILD_39.md).

## Build 40 — fundamental peer benchmarking and relative valuation

Build 40 adds strict caller-supplied peer valuation comparisons. Peer sets require exact sector/industry, currency, statement basis, matching valuation basis and fresh timezone-aware retrieval timestamps. The subject is excluded; at least five independent peers with valid multiples are required. Median, quartiles, range and descriptive percentile are reported, while IQR outliers are flagged but retained. Peer medians are not fair value or investment recommendations. See `docs/FUNDAMENTAL_PEER_BENCHMARKING_BUILD_40.md`.

## Build 41 — fundamental snapshot schema and ingestion integrity

Build 41 adds an offline structural audit of archived fundamental snapshots. It checks metadata, timezone-aware retrieval timestamps, statement containers and rows, parseable period ends, finite numeric values, duplicate fact keys and provider fetch errors. The engine exposes the result as `snapshot_integrity`, separately from accounting quality and temporal checks. Run `python scripts/audit_fundamental_snapshot_integrity.py` to create `data/reports/fundamental_snapshot_integrity_latest.json`. Unknown reporting basis remains unknown; missing values are not filled. This is structural validation, not an accounting audit or point-in-time availability guarantee. No Yahoo requests or usage budget are used. See [`docs/FUNDAMENTAL_SNAPSHOT_INTEGRITY_BUILD_41.md`](docs/FUNDAMENTAL_SNAPSHOT_INTEGRITY_BUILD_41.md).


## Build 42 — end-to-end research pipeline integration

Build 42 adds an offline, fail-closed integration audit across technical outputs, fundamental outputs and the static dashboard. It checks run metadata, CSV ticker identities, duplicate/blank tickers, report availability and dashboard schema. Both research stages must contain non-empty data before the audit can pass. Run `python scripts/audit_research_pipeline.py`; it writes `data/reports/research_pipeline_integrity_latest.json` and performs no Yahoo requests. This validates artifact integration, not market-data correctness or strategy performance. See [`docs/RESEARCH_PIPELINE_INTEGRATION_BUILD_42.md`](docs/RESEARCH_PIPELINE_INTEGRATION_BUILD_42.md).


## Build 43 — dashboard release QA and accessibility

Build 43 hardens the static dashboard for keyboard navigation, safer CSV exports and deterministic numeric sorting. Missing numeric values sort last instead of being coerced to zero; CSV cells beginning with spreadsheet formula characters are neutralised. Security rows can be opened with Enter/Space, and the detail panel is declared as an accessible modal dialog. Run `python scripts/audit_dashboard_release.py` for offline checks of HTML/JS references, duplicate IDs, local assets, payload schema and release safeguards. The audit does not perform browser rendering or prove live-data correctness. See `docs/DASHBOARD_RELEASE_QA_BUILD_43.md`.

## Build 44 — release hardening and acceptance gates

Run `python scripts/audit_release_readiness.py` for an offline release-readiness audit. It checks required project files, Python runtime compatibility, package-version consistency, dependency declaration coverage and active-universe schema. The report is written to `data/reports/release_readiness_latest.json`. Static readiness is deliberately separated from live acceptance: an empty active universe, unsupported local Python runtime, untested Yahoo ingestion, unexecuted fresh-runner persistence and unvalidated historical performance remain explicit blockers. The audit makes zero network requests and reserves zero usage budget. See [`docs/RELEASE_HARDENING_BUILD_44.md`](docs/RELEASE_HARDENING_BUILD_44.md).


## GitHub Pages deployment (Build 45)

The dashboard is a static, read-only site. GitHub Actions runs the Python research workflow; GitHub Pages serves only the generated frontend and JSON payload. The `Deploy research dashboard to GitHub Pages` workflow deploys on pushes to `main` and `data`. It takes application files from `main` and, when available, the latest validated `dashboard-data.json` from the persistence `data` branch. If no persisted snapshot exists, it keeps the committed empty-state dashboard payload.

**One-time setup:** push `main` to GitHub, then open **Settings → Pages → Build and deployment → Source** and select **GitHub Actions**. Run **Actions → Deploy research dashboard to GitHub Pages → Run workflow** once. GitHub will show the published URL in the `github-pages` environment and Settings → Pages. No Cloudflare credentials or personal access token are needed.

The public dashboard does not run Python, trigger Yahoo requests, or expose a data-refresh control. Actual research runs remain a separate manually dispatched GitHub Actions workflow. An empty dashboard is expected until a verified active universe and successful research run produce real reports. See [`docs/GITHUB_PAGES_DEPLOYMENT_BUILD_45.md`](docs/GITHUB_PAGES_DEPLOYMENT_BUILD_45.md) for setup and troubleshooting.


## Build 55 — historical Yahoo candidate inventory

Build 55 adds a local reconciliation ledger for repeated Yahoo India equity screener discoveries. After a discovery run, use `python scripts/reconcile_yahoo_universe.py --discovery-csv <saved-csv> --summary-json <saved-json>` to record per-run observations, first/last seen dates, new candidates, latest-run absences, duplicate/malformed symbols and metadata drift. Reusing `--run-id` is idempotent. The process is offline and does not change the active universe, verification registry, candidate file, research engines or monthly usage budget. Absence from a screener run is not delisting evidence; the historical union remains a Yahoo candidate inventory, not a complete NSE security master. See `docs/UNIVERSE_INTELLIGENCE_BUILD_55.md`.
