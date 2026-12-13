# Fundamental data reliability — Build 11

Build 11 adds conservative quality diagnostics around Yahoo Finance fundamental snapshots. It does not upgrade the provider data into audited or point-in-time financial statements.

## Statement basis and availability

- `statement_basis` is recorded as `unknown` unless the source explicitly supplies a value. yfinance is not treated as a reliable source of consolidated-versus-standalone identification.
- `availability_date` remains null unless explicitly supplied in a raw fact. Retrieval time is not substituted for publication time.
- Every snapshot retains its retrieval timestamp and provider label.

## Duplicate and conflicting facts

`assess_statement_facts()` checks duplicate keys (`ticker`, `statement_type`, `metric`, `period_end`) and distinguishes duplicate groups from groups with conflicting numeric values. The audit does not automatically select a winning revision. Ambiguous values are not silently resolved.

## Quarterly data

Quarterly facts are retained as reported by default. `quarterly_ytd_to_discrete()` is an explicit utility and only converts cumulative year-to-date values when the caller sets `cumulative_ytd=True`. Q2/Q3 are calculated as current YTD less prior YTD. Q4 requires a matching annual total and Q1-Q3 YTD. If the source convention is unknown, do not invoke this conversion.

The utility assumes fiscal year end month 3 (March) by default; override only when the issuer's fiscal calendar is known. It does not infer the reporting convention from the ticker or statement values.

## Accounting consistency diagnostic

A limited balance-sheet check compares Total Assets with Total Liabilities plus Stockholders Equity, with a 2% or 1-unit tolerance (whichever is larger). Provider line-item definitions and accounting presentation may differ. A REVIEW result is a prompt for investigation, not proof of an accounting error.

## Run the audit

After collecting snapshots:

```bash
python scripts/audit_fundamental_snapshots.py
```

Outputs:

- `data/reports/fundamental_quality_audit.csv`
- `data/reports/fundamental_quality_audit.json`

## Quality grade interpretation

The grade is a limited hygiene indicator based on observable issues such as duplicate keys, missing values, currency, retrieval time, statement basis and publication availability. It does not measure company quality, governance quality, audit quality, or investment attractiveness. A low grade may simply reflect provider metadata limitations.

## Still unresolved

- No reliable publication/available-at timestamps for historical point-in-time fundamental backtesting.
- Consolidated/standalone basis remains unknown for yfinance facts unless explicitly provided.
- No automatic revision-selection policy; conflicting duplicates require investigation.
- No guarantee that annual and quarterly provider statements use consistent line-item definitions.
- No full bank/NBFC/insurance specialist KPI coverage.
- No verified fundamental backtest.
