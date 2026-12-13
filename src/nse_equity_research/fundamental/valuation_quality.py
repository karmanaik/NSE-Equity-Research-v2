"""Valuation metric guards, provenance and coverage; no implicit unit conversion."""
from __future__ import annotations

import math
from typing import Any

FINANCIAL_SECTOR_TERMS = ("financial", "bank", "nbfc", "insurance", "capital markets", "credit")


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _metric(value: float | None, status: str, reason: str, **provenance: Any) -> dict:
    return {"value": value, "status": status, "reason": reason, **provenance}


def _currency_compatible(info: dict, metrics: dict) -> tuple[bool, str]:
    market_currency = info.get("currency")
    statement_currency = metrics.get("currency") or info.get("financial_currency")
    if not market_currency or not statement_currency:
        return False, "Currency metadata is missing for one or both inputs."
    if str(market_currency).upper() != str(statement_currency).upper():
        return False, f"Currency mismatch: market={market_currency}, statements={statement_currency}."
    return True, "Currency labels match; unit scale still requires explicit confirmation."


def _sector_is_financial(info: dict, metrics: dict) -> bool:
    text = " ".join(str(v or "") for v in (info.get("sector"), info.get("industry"), metrics.get("sector"), metrics.get("industry"))).lower()
    return any(term in text for term in FINANCIAL_SECTOR_TERMS)


def assess_valuation_reliability(metrics: dict, info: dict | None = None) -> dict:
    """Assess common multiples without treating invalid denominators as cheapness.

    Provider-supplied multiples are retained as reported observations, but are
    not recomputed or silently treated as verified. Recomputed ratios require
    compatible currencies and explicit unit-scale evidence.
    """
    info = info or {}
    financial = _sector_is_financial(info, metrics)
    currency_ok, currency_reason = _currency_compatible(info, metrics)
    market_unit = info.get("market_value_unit")
    statement_unit = metrics.get("statement_unit") or info.get("financial_statement_unit")
    scale_ok = bool(market_unit and statement_unit and str(market_unit) == str(statement_unit))
    unit_reason = "Explicit unit-scale labels match." if scale_ok else "Unit scale is unverified; no cross-source ratio is recomputed."

    pe = _number(info.get("trailingPE", metrics.get("trailing_pe")))
    earnings = _number(metrics.get("pat_latest"))
    if earnings is not None and earnings < 0:
        pe_result = _metric(None, "NOT_MEANINGFUL_NEGATIVE_EARNINGS", "Negative earnings make P/E unsuitable as a cheapness signal.", source="annual_PAT")
    elif earnings == 0:
        pe_result = _metric(None, "NOT_MEANINGFUL_ZERO_EARNINGS", "Zero earnings make P/E undefined.", source="annual_PAT")
    elif pe is None:
        pe_result = _metric(None, "UNAVAILABLE", "Provider P/E and usable earnings are unavailable.")
    elif pe <= 0:
        pe_result = _metric(None, "REVIEW_REQUIRED", "Provider P/E is non-positive despite no confirmed loss denominator.", source="provider_trailingPE")
    else:
        pe_result = _metric(pe, "PROVIDER_REPORTED_UNVERIFIED", "Positive provider-reported P/E retained; denominator period and calculation are not independently verified.", source="provider_trailingPE")

    pb = _number(info.get("priceToBook", metrics.get("price_to_book")))
    equity = _number(metrics.get("equity_latest"))
    if equity is not None and equity < 0:
        pb_result = _metric(None, "NOT_MEANINGFUL_NEGATIVE_BOOK_VALUE", "Negative book equity makes conventional P/B unsuitable.", source="annual_equity")
    elif equity == 0:
        pb_result = _metric(None, "NOT_MEANINGFUL_ZERO_BOOK_VALUE", "Zero book equity makes P/B undefined.", source="annual_equity")
    elif pb is None:
        pb_result = _metric(None, "UNAVAILABLE", "Provider P/B and usable book value are unavailable.")
    elif pb <= 0:
        pb_result = _metric(None, "REVIEW_REQUIRED", "Provider P/B is non-positive and requires source review.", source="provider_priceToBook")
    else:
        pb_result = _metric(pb, "PROVIDER_REPORTED_UNVERIFIED", "Positive provider-reported P/B retained; book-value basis is not independently verified.", source="provider_priceToBook")

    ev_ebitda = _number(info.get("enterpriseToEbitda"))
    ebitda = _number(metrics.get("ebitda_latest"))
    if financial:
        ev_result = _metric(None, "NOT_APPLICABLE_FINANCIAL_SECTOR", "EV/EBITDA is withheld for financial institutions because debt and interest are core operating inputs.")
    elif ebitda is not None and ebitda <= 0:
        ev_result = _metric(None, "NOT_MEANINGFUL_NON_POSITIVE_EBITDA", "EV/EBITDA requires positive EBITDA.", source="annual_EBITDA")
    elif ev_ebitda is None:
        ev_result = _metric(None, "UNAVAILABLE", "Provider EV/EBITDA is unavailable.")
    elif ev_ebitda <= 0:
        ev_result = _metric(None, "REVIEW_REQUIRED", "Provider EV/EBITDA is non-positive.", source="provider_enterpriseToEbitda")
    elif not currency_ok or not scale_ok:
        ev_result = _metric(None, "WITHHELD_UNIT_OR_CURRENCY_UNVERIFIED", f"{currency_reason} {unit_reason}", source="provider_enterpriseToEbitda")
    else:
        ev_result = _metric(ev_ebitda, "PROVIDER_REPORTED_UNIT_CHECKED", "Provider-reported multiple retained after explicit currency and unit metadata checks.", source="provider_enterpriseToEbitda")

    # TTM is selected only when the caller supplies a validated TTM value and basis.
    ttm_ebitda = _number(metrics.get("ebitda_ttm"))
    ttm_basis = metrics.get("ebitda_ttm_basis")
    if ttm_ebitda is not None and ttm_basis == "four_discrete_consecutive_quarters":
        denominator = {"value": ttm_ebitda, "basis": "TTM", "status": "EXPLICIT_DISCRETE_QUARTERS"}
    elif ebitda is not None:
        denominator = {"value": ebitda, "basis": "ANNUAL", "status": "ANNUAL_FALLBACK"}
    else:
        denominator = {"value": None, "basis": None, "status": "UNAVAILABLE"}

    measures = {"pe": pe_result, "pb": pb_result, "ev_ebitda": ev_result}
    available = sum(1 for item in measures.values() if item["value"] is not None)
    return {
        "metrics": measures,
        "denominator_selection": {"ebitda": denominator},
        "sector_classification": "FINANCIAL" if financial else "NON_FINANCIAL_OR_UNCLASSIFIED",
        "currency_compatibility": {"compatible": currency_ok, "reason": currency_reason},
        "unit_compatibility": {"compatible": scale_ok, "reason": unit_reason},
        "coverage": {"available_metrics": available, "total_metrics": len(measures), "ratio": available / len(measures)},
        "overall_status": "PARTIAL" if available else "INSUFFICIENT_DATA",
        "disclaimer": "Coverage is not valuation confidence, intrinsic value, or an investment recommendation.",
    }
