"""Conservative peer benchmarking and configurable fundamental screening.

Peer comparisons are descriptive. Companies are grouped by exact industry where
possible, with sector fallback only when the configured minimum group size is met.
No cross-sector ranking is produced and missing values are never imputed.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC
from statistics import mean
from typing import Any

# Higher values are preferable for these metrics; leverage and valuation multiples
# are inverted. The metric set is deliberately small and broadly interpretable.
METRIC_DIMENSIONS: dict[str, tuple[str, bool]] = {
    "revenue_cagr_3y": ("growth", True),
    "pat_cagr_3y": ("growth", True),
    "roe": ("profitability", True),
    "operating_margin": ("profitability", True),
    "net_margin": ("profitability", True),
    "debt_to_equity": ("balance_sheet", False),
    "trailing_pe": ("valuation", False),
    "price_to_book": ("valuation", False),
}


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _normalise_label(value: Any) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _valid_metric_value(metric: str, value: Any) -> float | None:
    """Reject mathematically misleading values for selected ratio metrics."""
    number = _finite_number(value)
    if number is None:
        return None
    # Negative P/E/PB often reflects losses or negative book equity, not a bargain.
    if metric in {"trailing_pe", "price_to_book", "ev_to_ebitda"} and number <= 0:
        return None
    # Negative D/E is generally a symptom of negative equity, not low leverage.
    if metric == "debt_to_equity" and number < 0:
        return None
    return number


def _percentile(value: float, peer_values: list[float], higher_is_better: bool) -> float:
    """Mid-rank percentile in [0, 100], with ties receiving average rank."""
    less = sum(item < value for item in peer_values)
    equal = sum(item == value for item in peer_values)
    rank = less + (equal + 1) / 2
    percentile = 100.0 * (rank - 1) / max(len(peer_values) - 1, 1)
    return percentile if higher_is_better else 100.0 - percentile


def _peer_group(record: Mapping[str, Any], records: Sequence[Mapping[str, Any]], minimum: int) -> tuple[str, list[Mapping[str, Any]]]:
    industry = _normalise_label(record.get("industry"))
    sector = _normalise_label(record.get("sector"))
    if industry:
        peers = [item for item in records if _normalise_label(item.get("industry")) == industry]
        if len(peers) >= minimum:
            return f"industry:{industry}", peers
    if sector:
        peers = [item for item in records if _normalise_label(item.get("sector")) == sector]
        if len(peers) >= minimum:
            return f"sector:{sector}", peers
    return "insufficient_peer_group", []


def compare_companies(
    records: Sequence[Mapping[str, Any]],
    minimum_peer_count: int = 5,
    minimum_dimensions: int = 3,
) -> list[dict[str, Any]]:
    """Return peer percentiles and a coverage-aware score for each company.

    `minimum_peer_count` includes the company itself. A dimension is available when
    at least that many group members have a finite value for one of its metrics.
    The composite requires at least three of four dimensions.
    """
    if minimum_peer_count < 3:
        raise ValueError("minimum_peer_count must be at least 3")
    if not 1 <= minimum_dimensions <= 4:
        raise ValueError("minimum_dimensions must be between 1 and 4")
    output: list[dict[str, Any]] = []
    for record in records:
        ticker = str(record.get("ticker") or "").strip().upper()
        group_name, peers = _peer_group(record, records, minimum_peer_count)
        if not peers:
            output.append({
                "ticker": ticker, "peer_group": group_name, "peer_count": 0,
                "metric_percentiles": {}, "dimension_scores": {},
                "dimension_coverage_pct": 0.0, "peer_score": None,
                "classification": "INSUFFICIENT_PEER_DATA",
            })
            continue

        metric_percentiles: dict[str, float] = {}
        dimension_values: dict[str, list[float]] = defaultdict(list)
        metric_coverage: dict[str, int] = {}
        for metric, (dimension, higher_is_better) in METRIC_DIMENSIONS.items():
            value = _valid_metric_value(metric, (record.get("metrics") or {}).get(metric))
            values = [
                parsed for item in peers
                if (parsed := _valid_metric_value(metric, (item.get("metrics") or {}).get(metric))) is not None
            ]
            metric_coverage[metric] = len(values)
            if value is None or len(values) < minimum_peer_count:
                continue
            percentile = _percentile(value, values, higher_is_better)
            metric_percentiles[metric] = round(percentile, 2)
            dimension_values[dimension].append(percentile)

        dimension_scores = {
            dimension: round(mean(values), 2)
            for dimension, values in dimension_values.items() if values
        }
        dimensions_expected = 4
        coverage = 100.0 * len(dimension_scores) / dimensions_expected
        score = round(mean(dimension_scores.values()), 2) if len(dimension_scores) >= minimum_dimensions else None
        if score is None:
            classification = "INSUFFICIENT_METRIC_COVERAGE"
        elif score >= 80:
            classification = "PEER_RELATIVE_LEADER"
        elif score >= 60:
            classification = "ABOVE_PEER_MEDIAN"
        elif score >= 40:
            classification = "AROUND_PEER_MEDIAN"
        else:
            classification = "BELOW_PEER_MEDIAN"
        output.append({
            "ticker": ticker, "peer_group": group_name, "peer_count": len(peers),
            "peer_rank": None,
            "metric_percentiles": metric_percentiles,
            "metric_peer_coverage": metric_coverage,
            "dimension_scores": dimension_scores,
            "dimension_coverage_pct": round(coverage, 1),
            "peer_score": score, "classification": classification,
            "limitations": [
                "Peer percentiles are relative to the supplied snapshot universe, not the complete NSE universe.",
                "Yahoo Finance sector and industry labels may be incomplete or inconsistent.",
                "Metric definitions and statement bases may not be comparable across companies.",
                "This score is not a forecast or investment recommendation.",
            ],
        })
    # Rank only within the exact peer group selected for each company. A missing
    # score is never ranked, and tied scores receive the average competition rank.
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in output:
        if item["peer_score"] is not None:
            by_group[item["peer_group"]].append(item)
    for group_items in by_group.values():
        ordered = sorted(group_items, key=lambda item: item["peer_score"], reverse=True)
        index = 0
        while index < len(ordered):
            end = index + 1
            while end < len(ordered) and ordered[end]["peer_score"] == ordered[index]["peer_score"]:
                end += 1
            average_rank = (index + 1 + end) / 2
            for item in ordered[index:end]:
                item["peer_rank"] = round(average_rank, 2)
            index = end
    return output



def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("quantile requires at least one value")
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def compare_peer_valuations(
    records: Sequence[Mapping[str, Any]],
    metrics: Sequence[str] = ("trailing_pe", "price_to_book", "ev_to_ebitda"),
    minimum_peer_count: int = 5,
    maximum_age_days: int = 120,
) -> list[dict[str, Any]]:
    """Compare valuation multiples only across explicitly comparable peers.

    The minimum is five *other* companies with valid values, excluding the subject.
    Exact sector and industry, currency, statement basis and per-metric valuation
    basis must match. Outliers are flagged but retained in the distribution.
    This function never estimates fair value or recommends a security.
    """
    from datetime import datetime

    if minimum_peer_count < 5:
        raise ValueError("minimum_peer_count must be at least 5 independent peers")
    if maximum_age_days < 0:
        raise ValueError("maximum_age_days cannot be negative")
    allowed = {"trailing_pe", "price_to_book", "ev_to_ebitda"}
    if not metrics or any(metric not in allowed for metric in metrics):
        raise ValueError(f"metrics must be selected from {sorted(allowed)}")

    def parsed_time(value: Any) -> datetime | None:
        if not value:
            return None
        try:
            dt = datetime.fromisoformat(str(value))
            if dt.tzinfo is None:
                return None
            return dt.astimezone(UTC)
        except (TypeError, ValueError):
            return None

    output: list[dict[str, Any]] = []
    for subject in records:
        ticker = str(subject.get("ticker") or "").strip().upper()
        subject_sector = _normalise_label(subject.get("sector"))
        subject_industry = _normalise_label(subject.get("industry"))
        subject_currency = _normalise_label(subject.get("currency"))
        subject_basis = _normalise_label(subject.get("statement_basis"))
        subject_time = parsed_time(subject.get("retrieved_at_utc"))
        comparable: list[Mapping[str, Any]] = []
        rejection_counts: dict[str, int] = defaultdict(int)
        seen_peer_tickers: set[str] = set()
        for candidate in records:
            candidate_ticker = str(candidate.get("ticker") or "").strip().upper()
            if not candidate_ticker or candidate_ticker == ticker:
                continue
            if candidate_ticker in seen_peer_tickers:
                rejection_counts["DUPLICATE_TICKER"] += 1
                continue
            seen_peer_tickers.add(candidate_ticker)
            reason = None
            if not subject_sector or not subject_industry or _normalise_label(candidate.get("sector")) != subject_sector or _normalise_label(candidate.get("industry")) != subject_industry:
                reason = "SECTOR_OR_INDUSTRY_MISMATCH"
            elif not subject_currency or _normalise_label(candidate.get("currency")) != subject_currency:
                reason = "CURRENCY_UNKNOWN_OR_MISMATCH"
            elif not subject_basis or _normalise_label(candidate.get("statement_basis")) != subject_basis:
                reason = "STATEMENT_BASIS_UNKNOWN_OR_MISMATCH"
            else:
                candidate_time = parsed_time(candidate.get("retrieved_at_utc"))
                if subject_time is None or candidate_time is None:
                    reason = "RETRIEVAL_TIMESTAMP_UNKNOWN"
                elif abs((subject_time - candidate_time).total_seconds()) > maximum_age_days * 86400:
                    reason = "STALE_SNAPSHOT"
            if reason:
                rejection_counts[reason] += 1
            else:
                comparable.append(candidate)

        metric_results: dict[str, Any] = {}
        for metric in metrics:
            subject_value = _valid_metric_value(metric, (subject.get("metrics") or {}).get(metric))
            subject_metric_basis = _normalise_label((subject.get("valuation_basis") or {}).get(metric))
            values: list[tuple[str, float]] = []
            for peer in comparable:
                peer_basis = _normalise_label((peer.get("valuation_basis") or {}).get(metric))
                if not subject_metric_basis or peer_basis != subject_metric_basis:
                    rejection_counts[f"{metric}:VALUATION_BASIS_UNKNOWN_OR_MISMATCH"] += 1
                    continue
                value = _valid_metric_value(metric, (peer.get("metrics") or {}).get(metric))
                if value is not None:
                    values.append((str(peer.get("ticker") or "").strip().upper(), value))
            peer_values = [value for _, value in values]
            if subject_value is None or len(peer_values) < minimum_peer_count:
                metric_results[metric] = {
                    "subject_value": subject_value, "peer_count": len(peer_values),
                    "status": "SUBJECT_METRIC_NOT_MEANINGFUL" if subject_value is None else "INSUFFICIENT_PEER_SAMPLE",
                    "peer_median": None, "q1": None, "q3": None, "minimum": None, "maximum": None,
                    "percentile": None, "outlier_peer_tickers": [],
                }
                continue
            q1, median, q3 = _quantile(peer_values, .25), _quantile(peer_values, .5), _quantile(peer_values, .75)
            iqr = q3 - q1
            outliers = [ticker for ticker, value in values if value < q1 - 1.5 * iqr or value > q3 + 1.5 * iqr]
            sorted_values = sorted(peer_values)
            less = sum(value < subject_value for value in sorted_values)
            equal = sum(value == subject_value for value in sorted_values)
            percentile = 100 * (less + equal / 2) / len(sorted_values)
            metric_results[metric] = {
                "subject_value": subject_value, "peer_count": len(peer_values), "status": "COMPARABLE",
                "peer_median": round(median, 4), "q1": round(q1, 4), "q3": round(q3, 4),
                "minimum": round(min(peer_values), 4), "maximum": round(max(peer_values), 4),
                "percentile": round(percentile, 2), "outlier_peer_tickers": outliers,
                "outliers_excluded": False,
                "interpretation": "Descriptive peer distribution only; lower multiples are not automatically undervaluation.",
            }
        output.append({
            "ticker": ticker, "peer_group": f"{subject_sector}|{subject_industry}" if subject_sector and subject_industry else None,
            "comparable_peer_tickers": sorted({str(item.get("ticker") or "").strip().upper() for item in comparable}),
            "comparable_peer_count": len(comparable), "minimum_independent_peers": minimum_peer_count,
            "metric_comparisons": metric_results, "rejected_peer_reasons": dict(rejection_counts),
            "provider": "yfinance", "retrieved_at_utc": subject.get("retrieved_at_utc"),
            "limitations": [
                "Peer set is limited to records explicitly supplied by the caller; it is not the complete NSE universe.",
                "Yahoo Finance classifications, financial statements and valuation multiples may be incomplete or inconsistent.",
                "Currency and statement-basis labels are compatibility checks, not audit verification.",
                "Peer medians and percentiles are not intrinsic value, fair value or price targets.",
                "Outliers are flagged for review and retained in the reported distribution.",
            ],
        })
    return output


def apply_fundamental_filters(
    record: Mapping[str, Any],
    filters: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply only explicitly configured thresholds; unavailable inputs are not passed."""
    filters = filters or {}
    metrics = record.get("metrics") or {}
    checks: list[dict[str, Any]] = []
    for metric, rule in filters.items():
        if not isinstance(rule, Mapping):
            raise TypeError(f"Filter rule for {metric} must be a mapping")
        if not rule or any(bound not in {"min", "max"} for bound in rule):
            raise ValueError(f"Filter rule for {metric} must contain min and/or max")
        lower = _finite_number(rule.get("min")) if "min" in rule else None
        upper = _finite_number(rule.get("max")) if "max" in rule else None
        if ("min" in rule and lower is None) or ("max" in rule and upper is None):
            raise ValueError(f"Filter bounds for {metric} must be finite numbers")
        if lower is not None and upper is not None and lower > upper:
            raise ValueError(f"Minimum filter exceeds maximum for {metric}")
        value = _finite_number(metrics.get(metric))
        if value is None:
            checks.append({"metric": metric, "value": None, "status": "NOT_EVALUABLE"})
            continue
        passed = True
        if lower is not None:
            passed = passed and value >= lower
        if upper is not None:
            passed = passed and value <= upper
        checks.append({"metric": metric, "value": value, "status": "PASS" if passed else "FAIL"})
    statuses = [item["status"] for item in checks]
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "NOT_EVALUABLE" in statuses:
        overall = "NOT_EVALUABLE"
    else:
        overall = "PASS" if checks else "NO_FILTERS_CONFIGURED"
    eligible = True if overall == "PASS" else False if overall in {"FAIL", "NOT_EVALUABLE"} else None
    return {"filter_checks": checks, "filter_status": overall,
            "eligible_under_configured_filters": eligible}


def build_company_research_report(
    record: Mapping[str, Any],
    peer_result: Mapping[str, Any],
    filter_result: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble an auditable company-level research summary without filling gaps."""
    return {
        "ticker": record.get("ticker"),
        "company_name": record.get("company_name"),
        "sector": record.get("sector"),
        "industry": record.get("industry"),
        "currency": record.get("currency"),
        "metrics": dict(record.get("metrics") or {}),
        "peer_comparison": dict(peer_result),
        "configured_screening": dict(filter_result or apply_fundamental_filters(record)),
        "interpretation": [
            "This report summarizes provider-derived observations and peer-relative comparisons.",
            "Missing metrics are unknown, not zero and not evidence of quality.",
            "The report is not personalized investment advice or a buy/sell instruction.",
        ],
    }
