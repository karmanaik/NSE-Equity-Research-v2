# Build 28 — Controlled universe promotion

## Purpose

Build 28 separates Yahoo-discovered/verified candidates from the securities that the technical and fundamental research engines are permitted to process. A successful Yahoo lookup is not an automatic promotion and is not proof of current NSE listing status.

## Candidate verification and pre-promotion history

`python scripts/run_universe_verification_queue.py --dry-run` previews due candidates without Yahoo requests or budget use.

A normal bounded queue run uses the existing monthly budget gate. For candidates that pass Yahoo equity verification, the same run captures up to the configured `candidate_history_period` (default `2y`) into `data/historical/market/<TICKER>.parquet`. This pre-promotion capture does not modify DuckDB or the active universe. It shares the queue run's reservation; it does not create another monthly run.

The local history audit is run with:

```bash
python scripts/run_universe_coverage_audit.py
```

It checks the supplied candidate file against local Parquet data. A promotion candidate must have at least 200 observations, a latest observation no more than 7 calendar days old, no duplicate dates, no missing OHLC rows, and no invalid OHLC rows. This is a basic data-quality gate, not exchange-calendar completeness certification.

## Human review

Prepare or extend the review template without overwriting existing decisions:

```bash
python scripts/manage_universe_promotion.py --prepare-review
```

Edit `config/universe_manual_reviews.csv`. In a GitHub `candidate_verification` run, a copy is also persisted as `data/reports/universe_manual_review_template_latest.csv`; copy that artifact into the application workspace before editing/committing it. For each candidate being considered, all of the following must be supplied:

- `issuer_identity_review`: `approved`
- `sector_industry_review`: `approved`
- `alias_review`: `cleared`
- `listing_scope_acknowledgement`: `yahoo_only_not_nse_certified`
- `reviewer`: non-empty reviewer identifier
- `reviewed_at_ist`: parseable review date/time
- `notes`: a non-empty explanation of the manual checks

The listing-scope acknowledgement is deliberate: the project is Yahoo-only and cannot independently certify current NSE listing status or completeness. Possible alias/name-change flags require human review; the software never merges them automatically.

## Promotion audit and explicit approval

Generate the eligibility report:

```bash
python scripts/manage_universe_promotion.py
```

The report is saved to `data/reports/universe_promotion_review_latest.csv`. A candidate must pass every technical/data gate and every human-review gate. A passed report only makes a candidate eligible; it does not promote it.

Promote only explicitly selected tickers:

```bash
python scripts/manage_universe_promotion.py \
  --promote \
  --tickers RELIANCE.NS TCS.NS \
  --approved-by "Your reviewer identifier" \
  --approval-notes "Reviewed eligibility report and manual review records." \
  --confirm "PROMOTE VERIFIED YAHOO TICKERS"
```

The command fails if any selected ticker is absent, blocked, already active, or missing the explicit confirmation phrase. The active file is `config/universe_active.csv`; commit reviewed changes to the application branch so future workflow runs receive the approved universe. The manual review CSV should also be committed to the application branch so the review trail is retained outside the rolling data branch.

## Engine enforcement

Market ingestion, technical screening, fundamental snapshots/analysis, and technical/portfolio validation now read only `config/universe_active.csv` through `load_active_universe`. The loader requires `approved_for_research`, an `.NS` ticker, sector/industry/model classification, promotion timestamp, and approver. It rejects an empty active universe and duplicate active tickers. The original five-symbol `universe_seed.csv` remains a smoke-test seed only and is no longer the production research universe.

## GitHub Actions modes

The budgeted workflow has two manually selected modes:

- `candidate_verification`: runs the bounded Yahoo verification/history capture and produces coverage, readiness and manual-review artifacts; it does not run research engines.
- `research_pipeline`: requires a non-empty approved active universe before reserving monthly budget or making Yahoo requests, then runs ingestion and both separate research engines.

Both modes share the same six-run/90-minute project budget ledger. The existing 15-minute workflow timeout, 100 MB snapshot ceiling, 250 MB persistence checkout ceiling, and 80% warning threshold remain in force. The candidate batch defaults to five in the workflow.

## Limitations

- Yahoo screener/metadata does not certify all NSE listings or current listing status.
- Sector mapping is a keyword prototype and requires human review.
- The 200-row threshold and 7-day freshness threshold are configurable project controls, not exchange rules.
- No live Yahoo request or GitHub Actions run is implied by local synthetic tests.
- No candidate is automatically promoted.
