"""Sector-specific valuation applicability and evidence gates.

This module does not calculate target prices or infer fair value. It identifies
which common valuation lenses are generally relevant for a sector and exposes
missing specialist inputs rather than substituting generic multiples.
"""
from __future__ import annotations

from typing import Any

from .sector_models import classify_sector

SECTOR_VALUATION_RULES: dict[str, dict[str, Any]] = {
    "bank": {
        "primary_methods": ["P/B with sustainable ROE and cost-of-equity context"],
        "secondary_methods": ["P/E on normalised positive earnings"],
        "not_applicable": ["EV/EBITDA", "industrial DCF based on operating FCF"],
        "specialist_inputs": ["GNPA/NNPA", "credit cost", "capital adequacy", "CASA/deposit mix", "slippage and provisioning trends"],
        "available_proxies": ["ROE", "ROA", "net interest margin", "loan-to-deposit"],
        "cautions": ["Book value quality depends on asset quality and provisioning.", "Reported equity and earnings require consistent standalone/consolidated basis."],
    },
    "nbfc": {
        "primary_methods": ["P/B with sustainable ROE and cost-of-equity context"],
        "secondary_methods": ["P/E on normalised positive earnings"],
        "not_applicable": ["EV/EBITDA", "industrial DCF based on operating FCF"],
        "specialist_inputs": ["GNPA/NNPA", "credit cost", "capital adequacy", "asset-liability maturity profile", "funding mix and cost"],
        "available_proxies": ["ROE", "ROA", "net interest margin"],
        "cautions": ["Leverage and funding structure are core operating characteristics.", "Book value must be interpreted with asset quality and provisioning."],
    },
    "insurance": {
        "primary_methods": ["P/B with sustainable ROE context; insurer-specific embedded-value analysis where reliable data exists"],
        "secondary_methods": ["P/E on normalised positive earnings"],
        "not_applicable": ["EV/EBITDA", "industrial DCF based on operating FCF"],
        "specialist_inputs": ["Embedded value", "VNB and VNB margin", "persistency", "solvency", "claims/loss ratio", "product and channel mix"],
        "available_proxies": ["ROE", "ROA", "premium-to-claims"],
        "cautions": ["Premiums are not directly comparable to ordinary industrial revenue.", "Accounting earnings may not capture new-business value or liability assumptions."],
    },
    "it_services": {
        "primary_methods": ["P/E on normalised earnings", "EV/EBITDA with verified enterprise-value inputs"],
        "secondary_methods": ["FCF yield or DCF when cash-flow and share-count units are verified"],
        "not_applicable": [],
        "specialist_inputs": ["Constant-currency growth", "utilisation", "attrition", "deal wins and order book", "client concentration"],
        "available_proxies": ["ROE", "ROA", "operating margin", "cash conversion"],
        "cautions": ["Currency translation and constant-currency growth need separate treatment.", "Acquisition-related amortisation can affect EBITDA comparability."],
    },
    "pharma": {
        "primary_methods": ["P/E on normalised earnings", "EV/EBITDA with verified enterprise-value inputs"],
        "secondary_methods": ["DCF only with defensible product, patent and pipeline assumptions"],
        "not_applicable": [],
        "specialist_inputs": ["Regulatory observations", "product/geography concentration", "R&D pipeline quality", "patent exposure", "plant compliance"],
        "available_proxies": ["ROE", "ROA", "R&D-to-revenue", "operating margin"],
        "cautions": ["One-off launches, remediation costs and regulatory events can distort earnings.", "R&D spend alone does not establish pipeline value."],
    },
    "fmcg": {
        "primary_methods": ["P/E on normalised earnings", "EV/EBITDA with verified enterprise-value inputs"],
        "secondary_methods": ["FCF yield and DCF with normalised margins and reinvestment"],
        "not_applicable": [],
        "specialist_inputs": ["Volume growth", "market share", "distribution reach", "brand/portfolio mix", "commodity pass-through"],
        "available_proxies": ["ROE", "ROA", "operating margin", "cash conversion"],
        "cautions": ["Revenue growth should be separated into volume, price and mix where possible.", "High multiples require durable growth and cash conversion evidence."],
    },
    "capital_goods": {
        "primary_methods": ["EV/EBITDA across a cycle with verified enterprise-value inputs", "P/E on normalised earnings"],
        "secondary_methods": ["DCF using order execution, working-capital and capex assumptions"],
        "not_applicable": [],
        "specialist_inputs": ["Order inflow", "order book", "execution conversion", "working-capital ageing", "customer concentration"],
        "available_proxies": ["ROE", "ROA", "operating margin", "cash conversion"],
        "cautions": ["Project timing and working-capital swings can distort annual earnings and cash flow.", "Peak-cycle margins should not be assumed to persist."],
    },
    "manufacturing": {
        "primary_methods": ["EV/EBITDA across a cycle with verified enterprise-value inputs", "P/E on normalised earnings"],
        "secondary_methods": ["P/B for asset-intensive businesses", "DCF with maintenance/growth capex separated"],
        "not_applicable": [],
        "specialist_inputs": ["Capacity utilisation", "realised pricing", "input-cost pass-through", "maintenance capex", "plant efficiency"],
        "available_proxies": ["ROE", "ROA", "operating margin", "cash conversion"],
        "cautions": ["Commodity and cyclical businesses require mid-cycle earnings rather than peak earnings.", "Book value may not reflect asset replacement cost or impairment risk."],
    },
    "general": {
        "primary_methods": ["P/E on normalised positive earnings; P/B where book equity is economically relevant"],
        "secondary_methods": ["EV/EBITDA only after sector, currency and unit checks"],
        "not_applicable": [],
        "specialist_inputs": ["Sector-specific operating KPIs", "normalised earnings and cash conversion"],
        "available_proxies": ["ROE", "ROA"],
        "cautions": ["Sector and business model are not sufficiently classified for specialist valuation guidance."],
    },
}


def _metric_status(valuation_quality: dict, key: str) -> str:
    item = (valuation_quality.get("metrics") or {}).get(key) or {}
    return str(item.get("status", "UNAVAILABLE"))


def assess_sector_valuation(
    info: dict | None = None,
    metrics: dict | None = None,
    sector_metrics: dict | None = None,
    valuation_quality: dict | None = None,
) -> dict:
    """Return sector-specific valuation lenses and metric evidence status."""
    info = info or {}
    metrics = metrics or {}
    sector_metrics = sector_metrics or {}
    valuation_quality = valuation_quality or {}
    model = classify_sector(info.get("sector"), info.get("industry"))
    rules = SECTOR_VALUATION_RULES[model]

    applicability = {
        "pe": "RELEVANT_WITH_POSITIVE_NORMALISED_EARNINGS",
        "pb": "RELEVANT_WITH_POSITIVE_BOOK_EQUITY",
        "ev_ebitda": "RELEVANT_ONLY_WITH_POSITIVE_EBITDA_AND_VERIFIED_EV_UNITS",
    }
    if model in {"bank", "nbfc", "insurance"}:
        applicability["ev_ebitda"] = "NOT_APPLICABLE_FINANCIAL_BUSINESS_MODEL"
    if model in {"bank", "nbfc"}:
        applicability["pb"] = "PRIMARY_LENS_SUBJECT_TO_ASSET_QUALITY_AND_ROE"
    elif model == "insurance":
        applicability["pb"] = "PRIMARY_LENS_WITH_EMBEDDED_VALUE_CAVEAT"

    metric_statuses = {key: _metric_status(valuation_quality, key) for key in ("pe", "pb", "ev_ebitda")}
    usable = [key for key, status in metric_statuses.items() if status in {"PROVIDER_REPORTED_UNVERIFIED", "PROVIDER_REPORTED_UNIT_CHECKED"}]
    missing_specialist = list(rules["specialist_inputs"])
    available_proxy_names = set((sector_metrics.get("available_metrics") or {}).keys())
    proxy_coverage = [name for name in rules["available_proxies"] if name in available_proxy_names]

    return {
        "sector_model": model,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "valuation_framework": {
            "primary_methods": list(rules["primary_methods"]),
            "secondary_methods": list(rules["secondary_methods"]),
            "not_applicable": list(rules["not_applicable"]),
        },
        "metric_applicability": applicability,
        "observed_metric_status": metric_statuses,
        "usable_observed_multiples": usable,
        "specialist_inputs_required_for_deeper_analysis": missing_specialist,
        "available_sector_proxy_metrics": proxy_coverage,
        "sector_proxy_coverage_pct": round(100 * len(proxy_coverage) / len(rules["available_proxies"]), 1) if rules["available_proxies"] else 0.0,
        "cautions": list(rules["cautions"]),
        "status": "SECTOR_FRAMEWORK_AVAILABLE" if model != "general" else "GENERAL_FRAMEWORK_ONLY",
        "disclaimer": "This is valuation-method guidance, not a fair-value estimate, target price, ranking or investment recommendation.",
    }
