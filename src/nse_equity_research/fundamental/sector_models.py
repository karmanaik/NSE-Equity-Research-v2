"""Sector-aware fundamental metrics with explicit unsupported-field handling.

The Yahoo Finance interface does not expose a stable, complete sector dataset. This
module therefore calculates only metrics backed by observed statement facts or info
fields and labels unavailable specialist metrics explicitly.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

import pandas as pd

SECTOR_RULES = {
    "bank": ("bank",),
    "nbfc": ("nbfc", "non-bank", "non bank", "consumer finance", "housing finance", "lending", "credit"),
    "insurance": ("insurance",),
    "it_services": ("information technology", "software - infrastructure", "software - application", "it services", "technology services"),
    "pharma": ("drug manufacturers", "pharmaceutical", "biotechnology", "life sciences"),
    "fmcg": ("consumer defensive", "packaged foods", "household products", "personal products", "tobacco"),
    "capital_goods": ("capital goods", "industrial machinery", "engineering", "electrical equipment"),
    "manufacturing": ("industrial", "manufacturing", "automobiles", "auto components", "chemicals", "building materials", "steel", "metals"),
}

ALIASES = {
    "interest_income": ("Interest Income", "Total Interest Income"),
    "interest_expense": ("Interest Expense", "Total Interest Expense"),
    "net_interest_income": ("Net Interest Income", "Net Interest Margin"),
    "loans": ("Loans", "Net Loans", "Total Loans"),
    "deposits": ("Deposits", "Total Deposits"),
    "gross_npa": ("Gross NPA", "Gross Non Performing Assets", "Gross Non-Performing Assets"),
    "net_npa": ("Net NPA", "Net Non Performing Assets", "Net Non-Performing Assets"),
    "capital_adequacy": ("Capital Adequacy Ratio", "Capital Ratio"),
    "premium_revenue": ("Premiums Earned", "Net Premiums Written", "Total Premiums"),
    "claims": ("Claims Paid", "Benefits and Claims", "Policyholder Benefits"),
    "rd_expense": ("Research And Development", "Research Development", "R&D Expenses"),
    "depreciation": ("Reconciled Depreciation", "Depreciation And Amortization"),
}

UNAVAILABLE_BY_MODEL = {
    "bank": ["GNPA/NNPA ratios", "CASA ratio", "credit cost", "capital adequacy ratio"],
    "nbfc": ["GNPA/NNPA ratios", "credit cost", "capital adequacy ratio", "ALM/liability maturity profile"],
    "insurance": ["VNB margin", "persistency ratios", "solvency ratio", "product/channel mix"],
    "it_services": ["deal wins", "attrition", "utilisation", "constant-currency growth"],
    "pharma": ["regulatory observations", "product/geography concentration", "R&D pipeline quality"],
    "fmcg": ["volume growth", "market share", "distribution reach", "commodity pass-through"],
    "capital_goods": ["order inflow", "order book", "execution conversion", "working-capital ageing"],
    "manufacturing": ["capacity utilisation", "order book where relevant", "realised pricing", "plant-level efficiency"],
    "general": ["sector-specific operating KPIs not exposed by the provider"],
}


def classify_sector(sector: str | None, industry: str | None) -> str:
    text = f"{sector or ''} {industry or ''}".lower()
    # More specific categories take precedence over broad industrial labels.
    for model in ("bank", "nbfc", "insurance", "it_services", "pharma", "fmcg", "capital_goods", "manufacturing"):
        if any(term in text for term in SECTOR_RULES[model]):
            return model
    return "general"


def _value(facts: pd.DataFrame, aliases: Iterable[str], period: str | None) -> float | None:
    if period is None or facts.empty:
        return None
    for alias in aliases:
        match = facts[(facts["metric"].str.casefold() == alias.casefold()) & (facts["period_end"] == period)]
        if not match.empty:
            values = pd.to_numeric(match["value"], errors="coerce").dropna().unique()
            # Conflicting duplicates may represent revisions or mixed statement bases.
            # Do not silently select the last row; withhold the ambiguous metric.
            if len(values) == 1:
                return float(values[0])
            if len(values) > 1:
                return None
    return None


def _ratio(a: float | None, b: float | None) -> float | None:
    if a is None or b in (None, 0):
        return None
    result = a / b
    return result if math.isfinite(result) else None


def calculate_sector_metrics(facts: pd.DataFrame, info: dict | None = None) -> dict:
    info = info or {}
    annual = facts[facts["period_basis"] == "annual"].copy() if not facts.empty else facts.copy()
    annual = annual[annual["statement_type"].str.endswith("annual")] if not annual.empty else annual
    periods = sorted(annual["period_end"].dropna().unique()) if not annual.empty else []
    latest = periods[-1] if periods else None
    model = classify_sector(info.get("sector"), info.get("industry"))
    raw = {key: _value(annual, aliases, latest) for key, aliases in ALIASES.items()}
    base = {
        "roe": info.get("returnOnEquity"),
        "roa": info.get("returnOnAssets"),
        "net_interest_margin": info.get("netInterestMargin"),
        "loan_to_deposit": _ratio(raw["loans"], raw["deposits"]),
        "gross_npa_pct": info.get("grossNPA"),
        "net_npa_pct": info.get("netNPA"),
        "capital_adequacy_pct": info.get("capitalAdequacyRatio"),
        "premium_to_claims": _ratio(raw["premium_revenue"], raw["claims"]),
        "rd_to_revenue": None,
    }
    revenue_aliases = ("Total Revenue", "Operating Revenue", "Revenue")
    revenue = _value(annual, revenue_aliases, latest)
    base["rd_to_revenue"] = _ratio(raw["rd_expense"], revenue)

    fields_by_model = {
        "bank": ["roe", "roa", "net_interest_margin", "loan_to_deposit", "gross_npa_pct", "net_npa_pct", "capital_adequacy_pct"],
        "nbfc": ["roe", "roa", "net_interest_margin", "gross_npa_pct", "net_npa_pct", "capital_adequacy_pct"],
        "insurance": ["roe", "roa", "premium_to_claims"],
        "it_services": ["roe", "roa"],
        "pharma": ["roe", "roa", "rd_to_revenue"],
        "fmcg": ["roe", "roa"],
        "capital_goods": ["roe", "roa"],
        "manufacturing": ["roe", "roa"],
        "general": ["roe", "roa"],
    }
    relevant = fields_by_model[model]
    available = {field: base[field] for field in relevant if isinstance(base.get(field), (int, float)) and math.isfinite(float(base[field]))}
    missing = [field for field in relevant if field not in available]
    return {
        "sector_model": model,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "period_end": latest,
        "metrics": base,
        "relevant_metrics": relevant,
        "available_metrics": available,
        "missing_metrics": missing,
        "coverage_pct": round(100 * len(available) / len(relevant), 1) if relevant else 0.0,
        "unavailable_provider_data": UNAVAILABLE_BY_MODEL[model],
        "status": "PARTIAL_SECTOR_DATA" if missing else "SECTOR_DATA_AVAILABLE",
        "warning": "Unavailable metrics are not assumed to be zero or satisfactory. Validate provider definitions before interpretation.",
    }
