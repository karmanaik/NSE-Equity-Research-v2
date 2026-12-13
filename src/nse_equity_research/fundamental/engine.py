"""End-to-end fundamental normalization, metrics, quality and prototype scoring."""
from __future__ import annotations

from nse_equity_research.common.research_audit import audit_fundamental_frame

from .metrics import calculate_annual_metrics
from .normalization import normalize_statement_rows
from .quality import assess_statement_facts, statement_consistency_checks
from .scoring import score_fundamentals
from .sector_models import calculate_sector_metrics
from .sector_valuation import assess_sector_valuation
from .snapshot_integrity import validate_fundamental_snapshot
from .temporal import audit_statement_temporal_integrity
from .valuation import calculate_valuation, classify_quality_vs_valuation
from .valuation_quality import assess_valuation_reliability


def analyse_fundamental_snapshot(snapshot: dict) -> dict:
    snapshot_integrity = validate_fundamental_snapshot(snapshot)
    facts = normalize_statement_rows(snapshot)
    metrics = calculate_annual_metrics(facts, snapshot.get("info") or {})
    scoring = score_fundamentals(metrics)
    sector_analysis = calculate_sector_metrics(facts, snapshot.get("info") or {})
    quality = assess_statement_facts(facts)
    consistency = statement_consistency_checks(facts)
    temporal_integrity = audit_statement_temporal_integrity([snapshot])
    valuation = calculate_valuation(metrics, snapshot.get("info") or {})
    quality_valuation = classify_quality_vs_valuation(scoring.get("overall_score"), valuation)
    valuation_quality = assess_valuation_reliability(metrics, snapshot.get("info") or {})
    sector_valuation = assess_sector_valuation(snapshot.get("info") or {}, metrics, sector_analysis, valuation_quality)
    return {
        "ticker": snapshot.get("ticker"),
        "retrieved_at_utc": snapshot.get("retrieved_at_utc"),
        "provider": snapshot.get("provider", "yfinance"),
        "statement_basis": snapshot.get("statement_basis", "unknown"),
        "metrics": metrics,
        "scoring": scoring,
        "valuation": valuation,
        "valuation_quality": valuation_quality,
        "sector_valuation": sector_valuation,
        "quality_vs_valuation": quality_valuation,
        "sector_analysis": sector_analysis,
        "data_quality": quality,
        "integrity_audit": audit_fundamental_frame(facts, metrics),
        "statement_consistency": consistency,
        "temporal_integrity": temporal_integrity,
        "snapshot_integrity": snapshot_integrity,
        "fact_rows": len(facts),
        "errors": snapshot.get("errors", {}),
        "limitations": [
            "Yahoo Finance data may be incomplete, revised or inconsistently classified.",
            "Consolidated versus standalone statement basis is not reliably exposed and remains unknown.",
            "Statement publication/availability dates are not reliably supplied; historical point-in-time backtesting is not supported.",
            "Quarterly values are not converted from cumulative YTD unless a caller explicitly establishes that source convention.",
            "Governance and capital-allocation dimensions are unavailable in this prototype.",
            "Sector models are partial: provider coverage does not include all specialist operating KPIs.",
            "Sector valuation frameworks identify generally relevant methods and missing evidence; they do not calculate fair value or sector-relative rankings.",
            "Sector metrics are descriptive coverage outputs, not a validated sector-specific investment score.",
            "Data-quality grades measure observable hygiene, not issuer quality or audited correctness.",
            "DCF scenarios are assumption-sensitive illustrations, not validated price targets; compatible units and current share count are required.",
            "Valuation multiples are provider-reported unless explicitly verified; negative earnings/book value, sector applicability and unit compatibility are guarded separately.",
            "Historical valuation percentiles and sector-relative valuation are withheld until point-in-time history and comparable peer data exist.",
            "Snapshot structural validation checks metadata and row shape only; PASS is not an accounting audit or data-correctness guarantee.",
        ],
    }
