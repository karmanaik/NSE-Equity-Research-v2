"""Deterministic integrity audits for technical and fundamental research inputs."""
from __future__ import annotations

import math

import pandas as pd

from .data_quality import assess_fundamental_facts, assess_price_quality


def _issue_list() -> list[str]:
    return []


def audit_technical_frame(prices: pd.DataFrame, indicators: pd.DataFrame | None = None) -> dict:
    """Audit source OHLCV and, when supplied, calculated indicator invariants."""
    quality = assess_price_quality(prices)
    issues = list(quality["issues"])
    frame = indicators if indicators is not None else prices
    checks = {
        "rsi_14": (0.0, 100.0),
        "adx_14": (0.0, 100.0),
        "plus_di_14": (0.0, 100.0),
        "minus_di_14": (0.0, 100.0),
    }
    for column, (lower, upper) in checks.items():
        if column in frame:
            values = pd.to_numeric(frame[column], errors="coerce").dropna()
            if ((values < lower) | (values > upper)).any():
                issues.append(f"indicator_out_of_range:{column}")
    for column in ("atr_14", "atr_pct", "relative_volume_20"):
        if column in frame:
            values = pd.to_numeric(frame[column], errors="coerce").dropna()
            if (values < 0).any():
                issues.append(f"negative_indicator:{column}")
    band_columns = {"bb_upper_20", "bb_middle_20", "bb_lower_20"}
    if band_columns.issubset(frame.columns):
        bands = frame[list(band_columns)].apply(pd.to_numeric, errors="coerce").dropna()
        if ((bands["bb_upper_20"] < bands["bb_middle_20"]) |
                (bands["bb_middle_20"] < bands["bb_lower_20"])).any():
            issues.append("bollinger_band_order_violation")
    return {
        "status": "PASS" if not issues else "FAIL",
        "source_quality": quality,
        "rows_checked": len(frame),
        "issues": sorted(set(issues)),
        "scope": "Deterministic structural checks; does not validate strategy profitability or provider correctness.",
    }


def audit_fundamental_frame(facts: pd.DataFrame, metrics: dict | None = None) -> dict:
    """Audit normalized statement facts and metric finiteness/semantic invariants."""
    quality = assess_fundamental_facts(facts)
    issues = list(quality["issues"])
    if not facts.empty and {"period_basis", "statement_type"}.issubset(facts.columns):
        mismatch = facts.apply(
            lambda row: ("annual" in str(row["statement_type"]).lower()) !=
                        (str(row["period_basis"]).lower() == "annual"), axis=1
        )
        if mismatch.any():
            issues.append("period_basis_statement_type_mismatch")
    if not facts.empty and "value" in facts:
        values = pd.to_numeric(facts["value"], errors="coerce")
        if (~values.dropna().map(math.isfinite)).any():
            issues.append("non_finite_fact_value")
    metrics = metrics or {}
    for key, low, high in (("gross_margin", -5.0, 5.0), ("operating_margin", -5.0, 5.0),
                           ("net_margin", -5.0, 5.0), ("roe", -10.0, 10.0),
                           ("roa", -10.0, 10.0)):
        value = metrics.get(key)
        if isinstance(value, (int, float)) and math.isfinite(float(value)) and not low <= value <= high:
            issues.append(f"metric_extreme_value:{key}")
    for key, value in metrics.items():
        if isinstance(value, (int, float)) and not math.isfinite(float(value)):
            issues.append(f"non_finite_metric:{key}")
    return {
        "status": "PASS" if not issues else "REVIEW",
        "source_quality": quality,
        "fact_rows_checked": len(facts),
        "metrics_checked": len(metrics),
        "issues": sorted(set(issues)),
        "scope": "Structural and broad plausibility checks; not an audit of issuer accounts or accounting policy.",
    }
