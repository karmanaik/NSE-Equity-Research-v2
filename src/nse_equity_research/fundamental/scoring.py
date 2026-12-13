"""Transparent prototype fundamental scoring with explicit coverage gating."""
from __future__ import annotations

WEIGHTS = {
    "growth": 20,
    "profitability_and_efficiency": 20,
    "financial_health": 15,
    "cash_flow_quality": 15,
    "valuation": 15,
    "governance": 10,
    "capital_allocation": 5,
}


def _higher_better(value, bands):
    if value is None:
        return None
    for threshold, score in bands:
        if value >= threshold:
            return score
    return 0.0


def _lower_better(value, bands):
    if value is None or value < 0:
        return None
    for threshold, score in bands:
        if value <= threshold:
            return score
    return 0.0


def _average(values):
    valid = [v for v in values if v is not None]
    return sum(valid) / len(valid) if valid else None


def score_fundamentals(metrics: dict) -> dict:
    """Return component scores; overall score requires at least 5/7 dimensions."""
    growth = _average([
        _higher_better(metrics.get("revenue_cagr_3y"), [(0.20, 100), (0.12, 80), (0.07, 65), (0.02, 50), (0, 35)]),
        _higher_better(metrics.get("pat_cagr_3y"), [(0.20, 100), (0.12, 80), (0.07, 65), (0.02, 50), (0, 35)]),
    ])
    sector = str(metrics.get("sector") or "").lower()
    industry = str(metrics.get("industry") or "").lower()
    financial_institution = ("financial" in sector or any(token in industry for token in
                              ("bank", "insurance", "credit", "lending", "capital markets")))
    profitability_inputs = [
        _higher_better(metrics.get("roe"), [(0.20, 100), (0.15, 80), (0.10, 60), (0.05, 40), (0, 20)])
    ]
    if not financial_institution:
        profitability_inputs.append(
            _higher_better(metrics.get("operating_margin"), [(0.25, 100), (0.18, 80), (0.12, 65), (0.06, 45), (0, 25)])
        )
    profitability = _average(profitability_inputs)
    if financial_institution:
        # Generic debt, interest-coverage and cash-conversion ratios are not comparable for lenders/insurers.
        health = None
        cash_quality = None
    else:
        health = _average([
            _lower_better(metrics.get("debt_to_equity"), [(0.25, 100), (0.5, 85), (1, 65), (2, 40)]),
            _higher_better(metrics.get("interest_coverage"), [(8, 100), (5, 80), (3, 60), (1.5, 40), (0, 20)]),
        ])
        cash_quality = _average([
            _higher_better(metrics.get("cfo_to_pat"), [(1.2, 100), (1.0, 85), (0.8, 65), (0.5, 40), (0, 20)]),
            _higher_better(metrics.get("free_cash_flow_latest"), [(0.01, 100), (0, 55)]),
        ])
    valuation = _average([
        _lower_better(metrics.get("trailing_pe"), [(12, 100), (18, 85), (25, 65), (35, 45), (50, 25)]),
        _lower_better(metrics.get("price_to_book"), [(1.5, 100), (2.5, 80), (4, 60), (6, 40), (10, 20)]),
    ])
    # yfinance does not provide a sufficiently complete, standardized governance assessment.
    governance = None
    # Historical dividend/buyback/capital-allocation series are not yet normalized.
    capital_allocation = None
    components = {
        "growth": growth,
        "profitability_and_efficiency": profitability,
        "financial_health": health,
        "cash_flow_quality": cash_quality,
        "valuation": valuation,
        "governance": governance,
        "capital_allocation": capital_allocation,
    }
    available = {k: v for k, v in components.items() if v is not None}
    coverage_count = len(available)
    coverage_weight = sum(WEIGHTS[k] for k in available)
    # Reweight only observed dimensions, but suppress an overall rating until at least 5 dimensions exist.
    overall = (sum(components[k] * WEIGHTS[k] for k in available) / coverage_weight
               if coverage_count >= 5 and coverage_weight else None)
    if overall is None:
        classification = "INSUFFICIENT_DATA"
    elif overall >= 85:
        classification = "HIGH_QUALITY_CANDIDATE"
    elif overall >= 70:
        classification = "QUALITY_CANDIDATE"
    elif overall >= 55:
        classification = "NEEDS_REVIEW"
    else:
        classification = "WEAK_PROFILE"
    return {
        "component_scores": components,
        "overall_score": round(overall, 2) if overall is not None else None,
        "classification": classification,
        "dimensions_available": coverage_count,
        "dimensions_required": 5,
        "weight_coverage_pct": round(coverage_weight, 2),
        "scoring_status": "PROTOTYPE_NOT_VALIDATED",
    }
