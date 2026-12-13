"""Offline release checks for the static dashboard shell and data payload."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "dashboard" / "index.html"
JS = ROOT / "dashboard" / "assets" / "app.js"
CSS = ROOT / "dashboard" / "assets" / "styles.css"
DATA = ROOT / "dashboard" / "data" / "dashboard.json"


def audit() -> dict:
    html, js = HTML.read_text(encoding="utf-8"), JS.read_text(encoding="utf-8")
    ids = re.findall(r'\bid=["\']([^"\']+)', html)
    duplicates = sorted(key for key, count in Counter(ids).items() if count > 1)
    referenced = set(re.findall(r"\$\(['\"]([^'\"]+)['\"]\)", js))
    missing = sorted(referenced - set(ids))
    external_assets = bool(re.search(r'<script[^>]+src=["\']https?://|<link[^>]+href=["\']https?://', html, re.IGNORECASE))
    forbidden_js = bool(re.search(r'\beval\s*\(|\bnew\s+Function\s*\(', js))
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    schema_ok = (
        isinstance(payload, dict)
        and isinstance(payload.get("schema_version"), str)
        and isinstance(payload.get("technical", {}).get("rows"), list)
        and isinstance(payload.get("fundamental", {}).get("rows"), list)
        and isinstance(payload.get("limitations"), list)
    )
    checks = {
        "html_present": HTML.is_file(),
        "javascript_present": JS.is_file(),
        "stylesheet_present": CSS.is_file(),
        "unique_html_ids": not duplicates,
        "javascript_dom_references_resolve": not missing,
        "no_external_assets": not external_assets,
        "no_dynamic_code_execution": not forbidden_js,
        "dashboard_payload_schema_valid": schema_ok,
        "keyboard_accessible_security_rows": 'role="button"' in js and "event.key==='Enter'" in js,
        "csv_formula_injection_guard": "const csvCell" in js and "[=+\\-@]" in js,
        "missing_values_remain_visible_as_unknown": "'—'" in js,
        "detail_panel_declared_as_dialog": 'role="dialog"' in html and 'aria-modal="true"' in html,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
            "duplicate_ids": duplicates, "unresolved_dom_ids": missing,
            "payload_schema_version": payload.get("schema_version"),
            "technical_rows": len(payload.get("technical", {}).get("rows", [])),
            "fundamental_rows": len(payload.get("fundamental", {}).get("rows", []))}


def main() -> int:
    result = audit()
    out = ROOT / "data" / "reports" / "dashboard_release_audit_latest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
