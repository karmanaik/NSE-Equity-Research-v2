"""Historical fundamental trend analysis from archived Yahoo Finance snapshots.

Outputs are descriptive observations, not point-in-time backtests. Statement
publication dates and consolidated/standalone basis are not reliably supplied by
Yahoo Finance; this module preserves those limitations rather than inferring them.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

import pandas as pd

ALIASES = {
    "revenue": ("Total Revenue", "Operating Revenue", "Revenue"),
    "ebitda": ("EBITDA", "Normalized EBITDA"),
    "pat": ("Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operation Net Minority Interest"),
    "eps": ("Basic EPS", "Diluted EPS"),
    "equity": ("Stockholders Equity", "Total Stockholder Equity", "Common Stock Equity"),
    "assets": ("Total Assets",),
    "debt": ("Total Debt", "Long Term Debt And Capital Lease Obligation"),
    "cash": ("Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"),
    "cfo": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"),
    "fcf": ("Free Cash Flow",),
    "operating_income": ("Operating Income", "EBIT"),
    "gross_profit": ("Gross Profit",),
}


def _numeric(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fact_value(frame: pd.DataFrame, aliases: Iterable[str], period: str) -> float | None:
    for alias in aliases:
        rows = frame[(frame["metric"] == alias) & (frame["period_end"] == period)]
        if rows.empty:
            continue
        values = pd.to_numeric(rows["value"], errors="coerce").dropna().unique()
        if len(values) == 1:
            return float(values[0])
        if len(values) > 1:
            return None
    return None


def _cagr(series: list[tuple[pd.Timestamp, float | None]]) -> float | None:
    usable = [(date, value) for date, value in series if value is not None and value > 0]
    if len(usable) < 2:
        return None
    start_date, start_value = usable[0]
    end_date, end_value = usable[-1]
    years = (end_date - start_date).days / 365.25
    if years < 1.5 or end_value <= 0 or start_value <= 0:
        return None
    try:
        result = (end_value / start_value) ** (1 / years) - 1
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    return result if math.isfinite(result) else None


def _direction(values: list[float | None], tolerance: float = 0.02) -> str:
    usable = [value for value in values if value is not None and math.isfinite(value)]
    if len(usable) < 2:
        return "INSUFFICIENT_HISTORY"
    first, last = usable[0], usable[-1]
    scale = max(abs(first), 1e-9)
    change = (last - first) / scale
    if change > tolerance:
        return "INCREASING"
    if change < -tolerance:
        return "DECREASING"
    return "BROADLY_STABLE"


def _series_summary(values: list[float | None]) -> dict:
    usable = [value for value in values if value is not None and math.isfinite(value)]
    if not usable:
        return {"observations": 0, "first": None, "latest": None, "change": None,
                "direction": "INSUFFICIENT_HISTORY", "mean": None, "standard_deviation": None,
                "minimum": None, "maximum": None}
    first, latest = usable[0], usable[-1]
    return {
        "observations": len(usable),
        "first": first,
        "latest": latest,
        "change": latest - first,
        "direction": _direction(usable),
        "mean": float(pd.Series(usable).mean()),
        "standard_deviation": float(pd.Series(usable).std(ddof=1)) if len(usable) >= 2 else None,
        "minimum": min(usable),
        "maximum": max(usable),
    }


def build_annual_fundamental_history(facts: pd.DataFrame) -> dict:
    """Build annual company trends without mixing statement bases or quarters.

    If multiple statement bases exist, each is returned separately. Unknown basis
    remains an explicit group and is never relabelled consolidated or standalone.
    """
    if facts is None or facts.empty:
        return {"status": "INSUFFICIENT_DATA", "statement_basis_groups": {},
                "limitations": ["No normalized annual statement facts were supplied."]}

    required = {"metric", "period_end", "value", "period_basis", "statement_type"}
    if not required.issubset(facts.columns):
        return {"status": "INVALID_INPUT", "missing_columns": sorted(required - set(facts.columns)),
                "statement_basis_groups": {}}

    annual = facts[facts["period_basis"].astype(str).eq("annual")].copy()
    annual = annual[annual["statement_type"].astype(str).str.endswith("annual")]
    if annual.empty:
        return {"status": "INSUFFICIENT_DATA", "statement_basis_groups": {},
                "limitations": ["No annual statement facts were supplied; quarterly facts are not mixed into annual trends."]}

    annual["period_end"] = pd.to_datetime(annual["period_end"], errors="coerce").dt.strftime("%Y-%m-%d")
    annual = annual.dropna(subset=["period_end"])
    if "statement_basis" not in annual:
        annual["statement_basis"] = "unknown"
    annual["statement_basis"] = annual["statement_basis"].fillna("unknown").replace("", "unknown")

    results: dict[str, dict] = {}
    for basis, basis_frame in annual.groupby("statement_basis", dropna=False):
        periods = sorted(basis_frame["period_end"].dropna().unique())
        rows: list[dict] = []
        for period in periods:
            vals = {key: _fact_value(basis_frame, aliases, period) for key, aliases in ALIASES.items()}

            def ratio(numerator: float | None, denominator: float | None) -> float | None:
                if numerator is None or denominator in (None, 0):
                    return None
                value = numerator / denominator
                return value if math.isfinite(value) else None

            rows.append({
                "period_end": period,
                "revenue": vals["revenue"], "ebitda": vals["ebitda"], "pat": vals["pat"], "eps": vals["eps"],
                "gross_margin": ratio(vals["gross_profit"], vals["revenue"]),
                "operating_margin": ratio(vals["operating_income"], vals["revenue"]),
                "net_margin": ratio(vals["pat"], vals["revenue"]),
                "roe_year_end_equity_proxy": ratio(vals["pat"], vals["equity"]),
                "roa_year_end_assets_proxy": ratio(vals["pat"], vals["assets"]),
                "debt_to_equity": ratio(vals["debt"], vals["equity"]),
                "net_debt": vals["debt"] - vals["cash"] if vals["debt"] is not None and vals["cash"] is not None else None,
                "cfo_to_pat": ratio(vals["cfo"], vals["pat"]),
                "free_cash_flow": vals["fcf"],
            })

        history = pd.DataFrame(rows)
        date_values = [(pd.Timestamp(row["period_end"]), row["revenue"]) for row in rows]
        pat_values = [(pd.Timestamp(row["period_end"]), row["pat"]) for row in rows]
        eps_values = [(pd.Timestamp(row["period_end"]), row["eps"]) for row in rows]
        metrics = [column for column in history.columns if column != "period_end"]
        summaries = {metric: _series_summary(history[metric].tolist()) for metric in metrics}
        summaries["revenue"]["cagr"] = _cagr(date_values)
        summaries["pat"]["cagr"] = _cagr(pat_values)
        summaries["eps"]["cagr"] = _cagr(eps_values)
        margin_stability = {}
        for margin in ("gross_margin", "operating_margin", "net_margin"):
            values = history[margin].dropna()
            margin_stability[margin] = {
                "observations": int(values.size),
                "standard_deviation": float(values.std(ddof=1)) if values.size >= 2 else None,
                "range": float(values.max() - values.min()) if values.size >= 2 else None,
                "interpretation": "descriptive_variability_only",
            }
        results[str(basis)] = {
            "annual_periods": rows,
            "periods_available": len(rows),
            "latest_period_end": periods[-1] if periods else None,
            "metric_trends": summaries,
            "margin_stability": margin_stability,
            "limitations": [
                "ROE and ROA use year-end equity/assets proxies, not average balance-sheet denominators.",
                "Trend direction describes movement, not whether the movement is economically favourable.",
                "CAGR is only reported for positive start/end observations and can omit intervening losses.",
                "Annual statement availability dates are not reliably supplied; this is not point-in-time backtesting.",
                f"Statement basis is recorded as {basis!r}; unknown is not assumed to mean consolidated or standalone.",
            ],
        }

    return {
        "status": "CALCULATED" if results else "INSUFFICIENT_DATA",
        "statement_basis_groups": results,
        "basis_groups_not_combined": len(results) > 1,
        "interpretation": "Historical descriptive analysis of provider-reported annual facts; not an investment score.",
    }


def summarize_dividend_events(events: pd.DataFrame | None) -> dict:
    """Summarize observed Yahoo dividend events; absence is not proof of no payout."""
    if events is None or events.empty:
        return {"status": "NO_EVENTS_OBSERVED", "annual_observations": [],
                "limitations": ["No dividend events were supplied; this does not establish that the company paid no dividends."]}
    frame = events.copy()
    if "action_type" in frame:
        frame = frame[frame["action_type"].astype(str).str.upper().eq("DIVIDEND")]
    if "Dividends" in frame and "cash_amount" not in frame:
        frame = frame.rename(columns={"Dividends": "cash_amount"})
    if "trade_date" in frame and "ex_date" not in frame:
        frame = frame.rename(columns={"trade_date": "ex_date"})
    if not {"ex_date", "cash_amount"}.issubset(frame.columns):
        return {"status": "INVALID_INPUT", "annual_observations": [],
                "missing_columns": [col for col in ("ex_date", "cash_amount") if col not in frame]}
    frame["ex_date"] = pd.to_datetime(frame["ex_date"], errors="coerce")
    frame["cash_amount"] = pd.to_numeric(frame["cash_amount"], errors="coerce")
    frame = frame.dropna(subset=["ex_date", "cash_amount"])
    frame = frame[frame["cash_amount"] > 0]
    if frame.empty:
        return {"status": "NO_EVENTS_OBSERVED", "annual_observations": [],
                "limitations": ["No positive dividend events were present in the supplied provider history."]}
    frame["calendar_year"] = frame["ex_date"].dt.year
    grouped = frame.groupby("calendar_year").agg(
        observed_dividend_event_count=("cash_amount", "count"),
        provider_event_amount_sum=("cash_amount", "sum"),
    ).reset_index()
    return {
        "status": "EVENTS_OBSERVED",
        "annual_observations": grouped.to_dict(orient="records"),
        "limitations": [
            "Provider event amounts are reported as supplied; split-normalized dividend-per-share history is not calculated.",
            "A missing event year may reflect incomplete provider history and is not proof of no dividend.",
            "Dividend events do not reveal the full capital-allocation policy or buyback history.",
        ],
    }


def summarize_valuation_observations(snapshots: list[dict], minimum_months: int = 12) -> dict:
    """Summarize archived provider P/E and P/B observations by month.

    Percentiles are withheld unless at least ``minimum_months`` distinct months
    spanning 365 days exist. These are archived snapshot observations, not a
    reconstructed point-in-time valuation series from published earnings.
    """
    rows = []
    for snapshot in snapshots:
        info = snapshot.get("info") or {}
        retrieved = pd.to_datetime(snapshot.get("retrieved_at_utc"), errors="coerce", utc=True)
        if pd.isna(retrieved):
            continue
        rows.append({
            "retrieved_at": retrieved,
            "trailing_pe": _numeric(info.get("trailingPE")),
            "price_to_book": _numeric(info.get("priceToBook")),
        })
    if not rows:
        return {"status": "INSUFFICIENT_OBSERVATIONS", "monthly_observations": [],
                "historical_percentiles": {"trailing_pe": None, "price_to_book": None}}
    frame = pd.DataFrame(rows).sort_values("retrieved_at")
    frame["month"] = frame["retrieved_at"].dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("M")
    monthly = frame.drop_duplicates("month", keep="last").sort_values("month").reset_index(drop=True)
    monthly["month"] = monthly["month"].astype(str)
    observations = []
    for row in monthly.to_dict(orient="records"):
        retrieved_at = row.get("retrieved_at")
        observations.append({
            "month": str(row.get("month")),
            "retrieved_at": retrieved_at.isoformat() if hasattr(retrieved_at, "isoformat") else str(retrieved_at),
            "trailing_pe": _numeric(row.get("trailing_pe")),
            "price_to_book": _numeric(row.get("price_to_book")),
        })

    percentiles = {}
    for metric in ("trailing_pe", "price_to_book"):
        valid = pd.to_numeric(monthly[metric], errors="coerce")
        valid = valid[valid.gt(0)]
        enough_span = False
        if len(valid) >= minimum_months:
            valid_months = pd.PeriodIndex(monthly.loc[valid.index, "month"], freq="M")
            enough_span = (valid_months.max() - valid_months.min()).n >= 11
        latest_value = _numeric(monthly.iloc[-1][metric]) if not monthly.empty else None
        if len(valid) >= minimum_months and enough_span and latest_value is not None and latest_value > 0:
            percentiles[metric] = float((valid <= latest_value).mean())
        else:
            percentiles[metric] = None
    return {
        "status": "OBSERVATIONS_AVAILABLE",
        "monthly_observations": observations,
        "observation_months": len(monthly),
        "historical_percentiles": percentiles,
        "percentile_method": "empirical_fraction_of_monthly_archived_provider_observations_at_or_below_latest_observation",
        "limitations": [
            "Percentiles describe archived Yahoo Finance snapshot observations, not independently reconstructed historical valuations.",
            "Snapshot collection cadence and provider revisions can bias the observed distribution.",
            "No publication-time earnings alignment is available; this is not point-in-time backtesting.",
        ],
    }
