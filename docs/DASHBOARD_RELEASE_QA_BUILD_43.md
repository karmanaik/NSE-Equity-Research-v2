# Build 43 — Dashboard release QA and accessibility

## Changes
- Numeric sorting now keeps null, blank and non-finite values at the bottom, rather than treating valid zero as missing.
- Security rows are keyboard focusable and open their detail panel with Enter or Space.
- Detail panel declares dialog semantics and modal state.
- CSV export neutralises cells beginning with spreadsheet formula characters (`=`, `+`, `-`, `@`, including leading whitespace/control characters) to reduce spreadsheet formula-injection risk.
- Offline release audit checks HTML IDs, JavaScript DOM references, local-only assets, payload schema, keyboard affordances and export safeguards.

## Commands
```bash
python scripts/audit_dashboard_release.py
```

## Scope and limitations
This is static-source and payload-schema QA. It is not a browser-based visual/accessibility audit, screen-reader certification, or proof that current research reports exist. Empty research rows remain a supported state. No Yahoo requests are made.
