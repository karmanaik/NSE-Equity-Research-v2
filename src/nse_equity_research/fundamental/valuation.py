"""Transparent valuation utilities; assumptions are illustrative, not price targets."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DCFScenario:
    name: str
    fcf_growth: float
    discount_rate: float
    terminal_growth: float


DEFAULT_DCF_SCENARIOS = (
    DCFScenario("conservative", 0.04, 0.13, 0.03),
    DCFScenario("base", 0.08, 0.11, 0.04),
    DCFScenario("optimistic", 0.12, 0.10, 0.05),
)


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def dcf_equity_value_per_share(
    free_cash_flow: float,
    net_debt: float,
    shares_outstanding: float,
    scenario: DCFScenario,
    forecast_years: int = 5,
) -> dict:
    """Calculate a simplified FCF-based DCF per share, preserving currency units.

    FCF, net debt and shares must use compatible units/currency. Yahoo Finance FCF
    is not guaranteed to equal standardized FCFF, so this is only an illustrative
    enterprise-value-style approximation. No hidden unit conversion is attempted.
    Negative/zero FCF and invalid terminal assumptions
    are rejected rather than producing a misleading valuation.
    """
    if free_cash_flow <= 0 or shares_outstanding <= 0 or forecast_years < 1:
        return {"status": "UNAVAILABLE", "reason": "FCF, shares and forecast horizon must be positive."}
    if scenario.discount_rate <= scenario.terminal_growth or scenario.discount_rate <= -1:
        return {"status": "UNAVAILABLE", "reason": "Discount rate must exceed terminal growth."}
    if scenario.fcf_growth <= -1 or scenario.terminal_growth < 0:
        return {"status": "UNAVAILABLE", "reason": "Growth assumptions are outside supported bounds."}

    projected = free_cash_flow
    present_value = 0.0
    for year in range(1, forecast_years + 1):
        projected *= 1 + scenario.fcf_growth
        present_value += projected / ((1 + scenario.discount_rate) ** year)

    terminal_value = projected * (1 + scenario.terminal_growth) / (
        scenario.discount_rate - scenario.terminal_growth
    )
    terminal_pv = terminal_value / ((1 + scenario.discount_rate) ** forecast_years)
    enterprise_value = present_value + terminal_pv
    equity_value = enterprise_value - net_debt
    per_share = equity_value / shares_outstanding
    if not math.isfinite(per_share):
        return {"status": "UNAVAILABLE", "reason": "DCF calculation produced a non-finite result."}
    return {
        "status": "CALCULATED",
        "scenario": scenario.name,
        "forecast_years": forecast_years,
        "fcf_growth": scenario.fcf_growth,
        "discount_rate": scenario.discount_rate,
        "terminal_growth": scenario.terminal_growth,
        "present_value_forecast_fcf": present_value,
        "present_value_terminal_value": terminal_pv,
        "enterprise_value": enterprise_value,
        "net_debt": net_debt,
        "equity_value": equity_value,
        "shares_outstanding": shares_outstanding,
        "value_per_share": per_share,
    }


def calculate_valuation(metrics: dict, info: dict | None = None) -> dict:
    """Return available multiples and scenario DCFs with explicit data gaps."""
    info = info or {}
    market_cap = _finite_number(info.get("marketCap", metrics.get("market_cap")))
    enterprise_value = _finite_number(info.get("enterpriseValue"))
    current_price = next((v for v in (
        _finite_number(info.get("currentPrice")),
        _finite_number(info.get("regularMarketPrice")),
        _finite_number(info.get("previousClose")),
    ) if v is not None and v > 0), None)
    shares = _finite_number(info.get("sharesOutstanding"))
    ebitda = _finite_number(metrics.get("ebitda_latest"))
    fcf = _finite_number(metrics.get("free_cash_flow_latest"))
    net_debt = _finite_number(metrics.get("net_debt"))

    ev_ebitda = enterprise_value / ebitda if enterprise_value is not None and ebitda and ebitda > 0 else None
    p_fcf = market_cap / fcf if market_cap is not None and fcf and fcf > 0 else None

    dcf = {}
    dcf_block_reason = None
    if fcf is None or fcf <= 0:
        dcf_block_reason = "Positive latest annual free cash flow is unavailable."
    elif shares is None or shares <= 0:
        dcf_block_reason = "Positive shares outstanding is unavailable."
    elif net_debt is None:
        dcf_block_reason = "Net debt cannot be calculated because debt or cash is missing."
    else:
        for scenario in DEFAULT_DCF_SCENARIOS:
            dcf[scenario.name] = dcf_equity_value_per_share(fcf, net_debt, shares, scenario)

    margin_of_safety = {}
    if current_price is not None:
        for name, result in dcf.items():
            value = result.get("value_per_share")
            margin_of_safety[name] = (value / current_price - 1) if value is not None else None

    return {
        "current_price": current_price,
        "market_cap": market_cap,
        "enterprise_value": enterprise_value,
        "trailing_pe": _finite_number(info.get("trailingPE", metrics.get("trailing_pe"))),
        "price_to_book": _finite_number(info.get("priceToBook", metrics.get("price_to_book"))),
        "ev_to_ebitda": ev_ebitda,
        "price_to_free_cash_flow": p_fcf,
        "dcf_scenarios": dcf,
        "dcf_unavailable_reason": dcf_block_reason,
        "margin_of_safety_vs_current_price": margin_of_safety,
        "historical_valuation_percentiles": None,
        "historical_valuation_status": "UNAVAILABLE_POINT_IN_TIME_PRICE_AND_FUNDAMENTAL_HISTORY_REQUIRED",
        "sector_relative_valuation": None,
        "sector_relative_status": "UNAVAILABLE_COMPARABLE_PEER_DATA_REQUIRED",
        "unit_warning": "No unit conversion is performed. FCF, net debt, market value and shares must be currency/unit compatible.",
        "status": "PARTIAL_PROVIDER_DATA",
    }


def classify_quality_vs_valuation(quality_score: float | None, valuation: dict) -> dict:
    """A descriptive matrix, not a buy/sell recommendation."""
    mos = valuation.get("margin_of_safety_vs_current_price", {}).get("base")
    if quality_score is None or mos is None:
        label = "INSUFFICIENT_DATA"
    elif quality_score >= 70 and mos >= 0.25:
        label = "HIGHER_QUALITY_POTENTIALLY_UNDERVALUED"
    elif quality_score >= 70 and mos >= 0:
        label = "HIGHER_QUALITY_NEAR_OR_BELOW_BASE_VALUE"
    elif quality_score >= 70:
        label = "HIGHER_QUALITY_ABOVE_BASE_VALUE"
    elif mos >= 0.25:
        label = "POTENTIAL_VALUE_REQUIRES_QUALITY_REVIEW"
    else:
        label = "QUALITY_OR_VALUATION_NEEDS_REVIEW"
    return {
        "classification": label,
        "quality_score_used": quality_score,
        "base_case_margin_of_safety": mos,
        "status": "DESCRIPTIVE_RESEARCH_MATRIX_NOT_INVESTMENT_ADVICE",
    }
