# Build 15 — Static research dashboard foundation

## Purpose

Build 15 introduces a dependency-light, static dashboard shell for the two independent research engines. It is intentionally read-only and does not connect to a broker, submit orders, or calculate new security scores in the browser.

## Architecture

- `dashboard/` contains the static HTML, CSS and vanilla JavaScript application.
- `dashboard/data/dashboard.json` is the browser data contract and currently contains an explicit empty state.
- `src/nse_equity_research/dashboard/exporter.py` converts existing research report files into the static JSON contract.
- `scripts/build_dashboard_data.py` runs the export step.
- No additional runtime dependency or external JavaScript CDN is required by the dashboard.

## Build and run

From the repository root, after installing the project dependencies:

```bash
python scripts/build_dashboard_data.py
python -m http.server 8000 --directory dashboard
```

Open `http://localhost:8000` in a browser. The dashboard is static and can be hosted by GitHub Pages once a durable data-publication workflow is selected.

## Data contract

The JSON payload has `schema_version`, `generated_at_utc`, `provider`, `scope_notice`, `technical`, `fundamental`, and `limitations` fields. The technical rows are adapted from `technical_screen_latest.csv`; fundamental rows prefer `fundamental_peer_screen.csv` and fall back to `fundamental_analysis.json` when the peer screen is absent.

The exporter does not fabricate missing values. It preserves nulls and records which report sources were used.

## Workspaces

### Technical

Search and filter by classification and strategy, sort by score/63-session return/price/RSI, inspect per-security strategy flags and indicative risk references, and export CSV.

### Fundamental

Search by ticker/company/industry, filter by sector and peer classification, sort by peer score/revenue CAGR/ROE/P/E, inspect metrics and peer context, and export CSV.

The two engines remain independent; no combined score is introduced.

## Limitations

- Dashboard data is only as current and complete as the source reports.
- The candidate universe is not proven to cover all NSE equities.
- Yahoo Finance is unofficial and may provide incomplete or revised values.
- Fundamental statement publication-time availability is not reliable; no point-in-time backtest claim is made.
- The app does not yet provide a durable data store or automatic cross-run persistence.
- This milestone provides the UI and data adapter, not public deployment. GitHub Actions runners are ephemeral; publication/deployment must wait until a persistence and artifact-promotion design is tested.
- No historical company price chart is displayed because the current screener report does not itself guarantee a durable, aligned per-security time series in the static payload.

## Safety and interpretation

All screens are research-only. Technical score classifications, strategy flags, fundamental peer percentiles and configured filter outcomes are descriptive outputs of prototype rules, not validated investment recommendations or order instructions.
