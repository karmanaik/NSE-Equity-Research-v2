"""Fixed-sleeve portfolio aggregation for independent single-ticker backtests.

This reports combined exposure and drawdown but does not coordinate orders,
reallocate cash between tickers, or model cross-asset execution constraints.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def aggregate_independent_sleeves(results: dict[str, dict]) -> dict:
    if not results:
        raise ValueError("At least one ticker backtest result is required")
    sleeves: dict[str, tuple[float, pd.DataFrame]] = {}
    all_dates: set[pd.Timestamp] = set()
    total_initial = 0.0
    for ticker, result in results.items():
        initial = float(result.get("initial_capital_inr", 0))
        if not math.isfinite(initial) or initial <= 0:
            raise ValueError(f"{ticker}: initial_capital_inr must be positive")
        curve = pd.DataFrame(result.get("equity_curve", []))
        if curve.empty or not {"date", "equity"}.issubset(curve.columns):
            raise ValueError(f"{ticker}: equity_curve must contain date and equity")
        curve["date"] = pd.to_datetime(curve["date"], errors="raise")
        if curve["date"].duplicated().any():
            raise ValueError(f"{ticker}: duplicate equity-curve dates")
        curve = curve.set_index("date").sort_index()
        if "gross_exposure_inr" not in curve:
            curve["gross_exposure_inr"] = 0.0
        curve["equity"] = pd.to_numeric(curve["equity"], errors="coerce")
        curve["gross_exposure_inr"] = pd.to_numeric(curve["gross_exposure_inr"], errors="coerce")
        if curve[["equity", "gross_exposure_inr"]].isna().any().any():
            raise ValueError(f"{ticker}: non-numeric or missing equity/exposure values")
        if (curve["gross_exposure_inr"] < 0).any():
            raise ValueError(f"{ticker}: gross exposure cannot be negative")
        sleeves[ticker] = (initial, curve)
        all_dates.update(curve.index)
        total_initial += initial

    dates = pd.DatetimeIndex(sorted(all_dates))
    portfolio = pd.DataFrame(index=dates)
    for ticker, (initial, curve) in sleeves.items():
        equity = curve["equity"].reindex(dates).ffill().fillna(initial)
        exposure = curve["gross_exposure_inr"].reindex(dates).ffill().fillna(0.0)
        portfolio[f"{ticker}__equity"] = equity
        portfolio[f"{ticker}__exposure"] = exposure
    equity_cols = [c for c in portfolio if c.endswith("__equity")]
    exposure_cols = [c for c in portfolio if c.endswith("__exposure")]
    portfolio["portfolio_equity_inr"] = portfolio[equity_cols].sum(axis=1)
    portfolio["gross_exposure_inr"] = portfolio[exposure_cols].sum(axis=1)
    portfolio["exposure_pct_of_initial_capital"] = portfolio["gross_exposure_inr"] / total_initial * 100
    drawdown = portfolio["portfolio_equity_inr"] / portfolio["portfolio_equity_inr"].cummax() - 1
    daily_returns = portfolio["portfolio_equity_inr"].pct_change().dropna()
    daily_std = daily_returns.std(ddof=1) if len(daily_returns) > 1 else np.nan
    sharpe = daily_returns.mean() / daily_std * math.sqrt(252) if np.isfinite(daily_std) and daily_std > 0 else None
    metrics = {
        "sleeve_count": len(sleeves),
        "initial_capital_inr": round(total_initial, 2),
        "ending_equity_inr": round(float(portfolio["portfolio_equity_inr"].iloc[-1]), 2),
        "total_return_pct": round(float((portfolio["portfolio_equity_inr"].iloc[-1] / total_initial - 1) * 100), 4),
        "max_drawdown_pct": round(float(drawdown.min() * 100), 4),
        "peak_gross_exposure_inr": round(float(portfolio["gross_exposure_inr"].max()), 2),
        "peak_exposure_pct_of_initial_capital": round(float(portfolio["exposure_pct_of_initial_capital"].max()), 4),
        "average_exposure_pct_of_initial_capital": round(float(portfolio["exposure_pct_of_initial_capital"].mean()), 4),
        "sharpe_daily_annualised": round(float(sharpe), 4) if sharpe is not None else None,
    }
    output = portfolio.reset_index(names="date")
    output["date"] = output["date"].astype(str)
    return {"metrics": metrics, "equity_curve": output.to_dict(orient="records"),
            "methodology": "Fixed independent ticker sleeves with separate initial capital; combined equity and gross exposure are aggregated on a union date index. No shared cash reallocation, cross-asset risk budgeting, or order coordination."}
