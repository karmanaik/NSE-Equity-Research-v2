"""Conservative quality checks for normalized fundamental statement facts.

The provider does not reliably expose consolidated/standalone basis or publication
availability timestamps. Those fields are therefore reported as unknown, never guessed.
"""
from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

FACT_KEY = ["ticker", "statement_type", "metric", "period_end"]


def _same_values(values: Iterable[object]) -> bool:
    cleaned = [None if pd.isna(v) else float(v) for v in values]
    non_null = [v for v in cleaned if v is not None]
    if len(non_null) <= 1:
        return True
    return max(non_null) - min(non_null) <= max(1e-9, abs(max(non_null)) * 1e-9)


def assess_statement_facts(facts: pd.DataFrame) -> dict:
    """Return issues and a transparent quality grade; do not repair source facts."""
    required = set(FACT_KEY + ["value"])
    missing_columns = sorted(required - set(facts.columns))
    if missing_columns:
        return {
            "grade": "UNUSABLE", "score": 0, "rows": len(facts),
            "issues": [f"missing_columns:{','.join(missing_columns)}"],
            "duplicate_keys": 0, "conflicting_duplicate_keys": 0,
        }

    issues: list[str] = []
    duplicate_mask = facts.duplicated(FACT_KEY, keep=False)
    duplicate_groups = facts.loc[duplicate_mask].groupby(FACT_KEY, dropna=False)
    conflicting = sum(not _same_values(group["value"].tolist()) for _, group in duplicate_groups)
    duplicate_count = int(facts.loc[duplicate_mask, FACT_KEY].drop_duplicates().shape[0])
    if duplicate_count:
        issues.append("duplicate_fact_keys_possible_revisions")
    if conflicting:
        issues.append("conflicting_duplicate_fact_values")
    if facts["value"].isna().any():
        issues.append("missing_fact_values")
    if "currency" not in facts.columns or facts["currency"].isna().all():
        issues.append("currency_unavailable")
    if "availability_date" not in facts.columns or facts["availability_date"].isna().all():
        issues.append("publication_availability_date_unavailable")
    if "statement_basis" not in facts.columns or facts["statement_basis"].fillna("unknown").eq("unknown").all():
        issues.append("consolidated_standalone_basis_unknown")
    if "retrieved_at_utc" not in facts.columns or facts["retrieved_at_utc"].isna().any():
        issues.append("retrieval_timestamp_missing")
    if "metric" in facts.columns and facts["metric"].fillna("").astype(str).str.strip().eq("").any():
        issues.append("blank_metric_names")

    score = max(0, 100 - 15 * len(issues))
    grade = "A" if not issues else "B" if score >= 80 else "C" if score >= 60 else "D" if score >= 40 else "UNUSABLE"
    return {
        "grade": grade, "score": score, "rows": len(facts), "issues": issues,
        "duplicate_keys": duplicate_count,
        "conflicting_duplicate_keys": int(conflicting),
        "interpretation": "Quality grade measures observable data hygiene, not financial statement correctness or issuer quality.",
    }


def quarterly_ytd_to_discrete(
    quarterly_facts: pd.DataFrame,
    annual_facts: pd.DataFrame | None = None,
    *,
    cumulative_ytd: bool = False,
    fiscal_year_end_month: int = 3,
) -> pd.DataFrame:
    """Convert cumulative YTD quarterly facts to discrete quarters only on explicit request.

    Yahoo quarterly statements are not assumed to be cumulative. Callers must explicitly
    set ``cumulative_ytd=True`` when source documentation establishes that convention.
    Q4 is derived from the matching annual total less Q1-Q3 YTD, when available.
    """
    if not 1 <= fiscal_year_end_month <= 12:
        raise ValueError("fiscal_year_end_month must be between 1 and 12")
    result = quarterly_facts.copy()
    if result.empty or not cumulative_ytd:
        if not result.empty:
            result["quarterly_value_basis"] = "reported_quarterly_unmodified"
        return result

    required = {"statement_type", "metric", "period_end", "value"}
    if not required.issubset(result.columns):
        raise ValueError(f"quarterly_facts missing columns: {sorted(required - set(result.columns))}")

    result["_period"] = pd.to_datetime(result["period_end"], errors="coerce")
    result = result[result["_period"].notna()].copy()
    # Fiscal year is labelled by the calendar year in which it ends.
    result["_fy_end_year"] = result["_period"].dt.year + (result["_period"].dt.month > fiscal_year_end_month).astype(int)
    result["_quarter"] = (((result["_period"].dt.month - fiscal_year_end_month - 1) % 12) // 3) + 1
    result["discrete_value"] = pd.to_numeric(result["value"], errors="coerce")

    group_cols = [c for c in ["ticker", "statement_type", "metric", "_fy_end_year"] if c in result.columns]
    annual_lookup: dict[tuple, float] = {}
    if annual_facts is not None and not annual_facts.empty:
        annual = annual_facts.copy()
        annual["_period"] = pd.to_datetime(annual["period_end"], errors="coerce")
        annual = annual[annual["_period"].notna()].copy()
        annual["_fy_end_year"] = annual["_period"].dt.year
        annual["_statement_family"] = annual["statement_type"].astype(str).str.replace("_annual", "", regex=False)
        annual_group_cols = [c for c in ["ticker", "_statement_family", "metric", "_fy_end_year"] if c in annual.columns]
        for key, group in annual.groupby(annual_group_cols, dropna=False):
            values = pd.to_numeric(group["value"], errors="coerce").dropna().unique()
            if len(values) == 1:
                annual_lookup[key if isinstance(key, tuple) else (key,)] = float(values[0])

    for key, group in result.groupby(group_cols, dropna=False):
        key_tuple = key if isinstance(key, tuple) else (key,)
        ordered = group.sort_values("_period")
        previous_ytd = None
        for idx, row in ordered.iterrows():
            quarter = int(row["_quarter"])
            current_ytd = pd.to_numeric(pd.Series([row["value"]]), errors="coerce").iloc[0]
            discrete = float("nan")
            method = "unavailable_missing_ytd"
            if pd.notna(current_ytd):
                if quarter == 1:
                    discrete, method = float(current_ytd), "q1_equals_ytd"
                elif quarter in (2, 3) and previous_ytd is not None:
                    discrete, method = float(current_ytd - previous_ytd), "current_ytd_minus_prior_ytd"
                elif quarter == 4:
                    lookup_key = list(key_tuple)
                    if "statement_type" in group_cols:
                        position = group_cols.index("statement_type")
                        lookup_key[position] = str(lookup_key[position]).replace("_quarterly", "")
                    annual_total = annual_lookup.get(tuple(lookup_key))
                    if annual_total is not None and previous_ytd is not None:
                        discrete, method = float(annual_total - previous_ytd), "annual_minus_q1_q3_ytd"
            result.at[idx, "discrete_value"] = discrete
            result.at[idx, "quarterly_value_basis"] = method
            if pd.notna(current_ytd):
                previous_ytd = float(current_ytd)

    result["value"] = result["discrete_value"]
    result["period_basis"] = "quarterly_discrete_derived"
    return result.drop(columns=["_period", "_fy_end_year", "_quarter", "discrete_value"], errors="ignore").reset_index(drop=True)


def statement_consistency_checks(facts: pd.DataFrame) -> dict:
    """Check a limited set of accounting identities where all required facts exist."""
    aliases = {
        "assets": {"total assets"},
        "liabilities": {"total liabilities"},
        "equity": {"stockholders equity", "total stockholder equity", "common stock equity"},
    }
    findings: list[dict] = []
    if facts.empty:
        return {"checks_run": 0, "findings": findings, "status": "NO_FACTS"}
    annual = facts[facts.get("period_basis", pd.Series(index=facts.index, dtype=object)) == "annual"]
    for ticker in annual.get("ticker", pd.Series(dtype=object)).dropna().unique():
        subset = annual[annual["ticker"] == ticker]
        periods = subset["period_end"].dropna().unique()
        for period in periods:
            point = subset[subset["period_end"] == period]
            values: dict[str, float | None] = {}
            for label, names in aliases.items():
                rows = point[point["metric"].str.casefold().isin(names)]
                nums = pd.to_numeric(rows["value"], errors="coerce").dropna().unique()
                values[label] = float(nums[0]) if len(nums) == 1 else None
            if all(values[name] is not None for name in ("assets", "liabilities", "equity")):
                assets = values["assets"]
                rhs = values["liabilities"] + values["equity"]
                difference = assets - rhs
                tolerance = max(1.0, abs(assets) * 0.02)
                findings.append({
                    "ticker": ticker, "period_end": period,
                    "check": "assets_approximately_liabilities_plus_equity",
                    "difference": difference, "tolerance": tolerance,
                    "status": "PASS" if abs(difference) <= tolerance else "REVIEW",
                })
    return {
        "checks_run": len(findings), "findings": findings,
        "status": "NO_APPLICABLE_CHECKS" if not findings else "REVIEW_REQUIRED" if any(x["status"] == "REVIEW" for x in findings) else "PASS",
        "warning": "Provider line-item definitions and reporting basis may differ; this is a diagnostic, not an audit opinion.",
    }
