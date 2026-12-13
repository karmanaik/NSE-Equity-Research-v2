"""Conservative annual fundamental metric calculations from normalized facts."""
from __future__ import annotations

import math
from collections.abc import Iterable

import pandas as pd

ALIASES = {
    "revenue": ["Total Revenue", "Operating Revenue", "Revenue"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "pat": ["Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operation Net Minority Interest"],
    "eps": ["Basic EPS", "Diluted EPS"],
    "total_assets": ["Total Assets"],
    "equity": ["Stockholders Equity", "Total Stockholder Equity", "Common Stock Equity"],
    "total_debt": ["Total Debt", "Long Term Debt And Capital Lease Obligation"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "free_cash_flow": ["Free Cash Flow"],
    "operating_income": ["Operating Income", "EBIT"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "gross_profit": ["Gross Profit"],
}


def _first_value(frame: pd.DataFrame, aliases: Iterable[str], period: str) -> float | None:
    for alias in aliases:
        rows = frame[(frame["metric"] == alias) & (frame["period_end"] == period)]
        if not rows.empty:
            values = pd.to_numeric(rows["value"], errors="coerce").dropna().unique()
            # Conflicting duplicate facts are ambiguous; do not choose an arbitrary row.
            if len(values) == 1:
                return float(values[0])
            if len(values) > 1:
                return None
    return None


def _cagr(values: list[tuple[str, float | None]], years: int) -> float | None:
    usable = [(pd.Timestamp(d), v) for d, v in values if v is not None and v > 0]
    usable.sort(key=lambda item: item[0])
    if len(usable) < 2:
        return None
    end_date, end_value = usable[-1]
    target = end_date - pd.DateOffset(years=years)
    eligible = [item for item in usable[:-1] if item[0] <= target + pd.DateOffset(months=6)]
    if not eligible:
        return None
    start_date, start_value = eligible[-1]
    elapsed = (end_date - start_date).days / 365.25
    if elapsed < years * 0.65 or elapsed <= 0:
        return None
    try:
        return (end_value / start_value) ** (1 / elapsed) - 1
    except (ZeroDivisionError, ValueError, OverflowError):
        return None


def calculate_annual_metrics(facts: pd.DataFrame, info: dict | None = None) -> dict:
    """Calculate available metrics. Quarterly data is deliberately not mixed with annual data."""
    info = info or {}
    annual = facts[facts["period_basis"] == "annual"].copy() if not facts.empty else facts.copy()
    annual = annual[annual["statement_type"].str.endswith("annual")] if not annual.empty else annual
    periods = sorted(annual["period_end"].dropna().unique()) if not annual.empty else []
    latest = periods[-1] if periods else None
    vals: dict[str, float | None] = {}
    for key, aliases in ALIASES.items():
        vals[key] = _first_value(annual, aliases, latest) if latest else None

    revenue_series = [(p, _first_value(annual, ALIASES["revenue"], p)) for p in periods]
    pat_series = [(p, _first_value(annual, ALIASES["pat"], p)) for p in periods]
    eps_series = [(p, _first_value(annual, ALIASES["eps"], p)) for p in periods]
    growth = {
        "revenue_cagr_3y": _cagr(revenue_series, 3),
        "revenue_cagr_5y": _cagr(revenue_series, 5),
        "pat_cagr_3y": _cagr(pat_series, 3),
        "pat_cagr_5y": _cagr(pat_series, 5),
        "eps_cagr_3y": _cagr(eps_series, 3),
        "eps_cagr_5y": _cagr(eps_series, 5),
    }

    def ratio(numerator: float | None, denominator: float | None, multiplier: float = 1.0):
        if numerator is None or denominator in (None, 0):
            return None
        return numerator / denominator * multiplier

    market_cap = info.get("marketCap")
    trailing_pe = info.get("trailingPE")
    price_to_book = info.get("priceToBook")
    operating_cash_flow = vals["operating_cash_flow"]
    pat = vals["pat"]
    total_debt = vals["total_debt"]
    cash = vals["cash"]
    interest = vals["interest_expense"]
    metrics = {
        **growth,
        "latest_period_end": latest,
        "annual_periods_available": len(periods),
        "revenue_latest": vals["revenue"],
        "ebitda_latest": vals["ebitda"],
        "pat_latest": pat,
        "equity_latest": vals["equity"],
        "eps_latest": vals["eps"],
        "gross_margin": ratio(vals["gross_profit"], vals["revenue"]),
        "operating_margin": ratio(vals["operating_income"], vals["revenue"]),
        "net_margin": ratio(pat, vals["revenue"]),
        "roe": ratio(pat, vals["equity"]),
        "roa": ratio(pat, vals["total_assets"]),
        "debt_to_equity": ratio(total_debt, vals["equity"]),
        "net_debt": (total_debt - cash) if total_debt is not None and cash is not None else None,
        "interest_coverage": ratio(vals["operating_income"], interest),
        "current_ratio": ratio(vals["current_assets"], vals["current_liabilities"]),
        "cfo_to_pat": ratio(operating_cash_flow, pat),
        "free_cash_flow_latest": vals["free_cash_flow"],
        "market_cap": market_cap if isinstance(market_cap, (int, float)) else None,
        "trailing_pe": trailing_pe if isinstance(trailing_pe, (int, float)) else None,
        "price_to_book": price_to_book if isinstance(price_to_book, (int, float)) else None,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "currency": info.get("currency"),
    }
    return {k: (v if v is None or not isinstance(v, float) or math.isfinite(v) else None)
            for k, v in metrics.items()}
