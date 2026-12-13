"""Data-quality diagnostics for market bars and normalized fundamental facts."""
from __future__ import annotations

import pandas as pd


def assess_price_quality(frame: pd.DataFrame) -> dict:
    required = {"Open", "High", "Low", "Close", "Volume"}
    missing_columns = sorted(required - set(frame.columns))
    if missing_columns:
        return {"grade": "UNUSABLE", "score": 0, "rows": len(frame),
                "issues": [f"missing_columns:{','.join(missing_columns)}"]}
    data = frame.copy()
    issues: list[str] = []
    if data.index.has_duplicates:
        issues.append("duplicate_timestamps")
    if not data.index.is_monotonic_increasing:
        issues.append("timestamps_not_ascending")
    numeric = data[list(required)].apply(pd.to_numeric, errors="coerce")
    if numeric.isna().any().any():
        issues.append("missing_or_non_numeric_ohlcv")
    if (numeric[["Open", "High", "Low", "Close"]] <= 0).any().any():
        issues.append("non_positive_price")
    if (numeric["Volume"] < 0).any():
        issues.append("negative_volume")
    invalid_range = (numeric["High"] < numeric[["Open", "Low", "Close"]].max(axis=1)) | (
        numeric["Low"] > numeric[["Open", "High", "Close"]].min(axis=1)
    )
    if invalid_range.any():
        issues.append("invalid_ohlc_relationship")
    score = max(0, 100 - 20 * len(issues))
    grade = "A" if not issues else "B" if score >= 80 else "C" if score >= 60 else "D" if score >= 40 else "UNUSABLE"
    return {"grade": grade, "score": score, "rows": len(data), "issues": issues}


def assess_fundamental_facts(frame: pd.DataFrame) -> dict:
    required = {"ticker", "statement_type", "metric", "period_end", "value"}
    missing_columns = sorted(required - set(frame.columns))
    if missing_columns:
        return {"grade": "UNUSABLE", "score": 0, "rows": len(frame),
                "issues": [f"missing_columns:{','.join(missing_columns)}"]}
    issues: list[str] = []
    keys = ["ticker", "statement_type", "metric", "period_end"]
    if frame.duplicated(keys, keep=False).any():
        issues.append("duplicate_fact_keys_possible_revisions")
    if frame["value"].isna().any():
        issues.append("missing_fact_values")
    if "availability_date" not in frame.columns or frame["availability_date"].isna().all():
        issues.append("publication_availability_date_unavailable")
    if "currency" not in frame.columns or frame["currency"].isna().all():
        issues.append("currency_unavailable")
    score = max(0, 100 - 20 * len(issues))
    grade = "A" if not issues else "B" if score >= 80 else "C" if score >= 60 else "D" if score >= 40 else "UNUSABLE"
    return {"grade": grade, "score": score, "rows": len(frame), "issues": issues}
