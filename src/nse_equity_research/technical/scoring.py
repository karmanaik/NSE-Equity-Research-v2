"""Missingness-aware technical scoring. Rules are research candidates, not orders."""
import math

import pandas as pd

WEIGHTS = {
    "trend": 20,
    "momentum": 20,
    "relative_strength": 20,
    "volume": 15,
    "price_action": 15,
    "volatility_and_risk": 10,
}


def _number(row: pd.Series, key: str) -> float:
    try:
        value = float(row.get(key))
        return value if math.isfinite(value) else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def score_latest(indicators: pd.DataFrame, benchmark_return_63d: float | None = None) -> dict:
    if indicators.empty:
        raise ValueError("Cannot score an empty indicator frame")
    row = indicators.iloc[-1]
    v = {key: _number(row, key) for key in (
        "Close", "sma_50", "sma_200", "rsi_14", "macd", "macd_signal",
        "relative_volume_20", "prior_20d_high", "atr_pct", "return_63d_pct"
    )}
    c = {}
    if all(math.isfinite(v[k]) for k in ("Close", "sma_50", "sma_200")):
        c["trend"] = (10 if v["Close"] > v["sma_50"] else 0) + (10 if v["sma_50"] > v["sma_200"] else 0)
    else: c["trend"] = None
    if all(math.isfinite(v[k]) for k in ("rsi_14", "macd", "macd_signal")):
        c["momentum"] = (10 if 50 <= v["rsi_14"] <= 75 else 0) + (10 if v["macd"] > v["macd_signal"] else 0)
    else: c["momentum"] = None
    if benchmark_return_63d is not None and math.isfinite(v["return_63d_pct"]):
        excess = v["return_63d_pct"] - benchmark_return_63d
        c["relative_strength"] = 20 if excess >= 5 else 15 if excess >= 2 else 10 if excess > 0 else 0
    else: c["relative_strength"] = None
    if math.isfinite(v["relative_volume_20"]):
        c["volume"] = 15 if v["relative_volume_20"] >= 1.5 else 10 if v["relative_volume_20"] >= 1.2 else 5 if v["relative_volume_20"] >= 1 else 0
    else: c["volume"] = None
    if math.isfinite(v["Close"]) and math.isfinite(v["prior_20d_high"]):
        c["price_action"] = 15 if v["Close"] > v["prior_20d_high"] else 0
    else: c["price_action"] = None
    if math.isfinite(v["atr_pct"]):
        c["volatility_and_risk"] = 10 if 0 < v["atr_pct"] <= 4 else 5 if v["atr_pct"] <= 6 else 0
    else: c["volatility_and_risk"] = None

    available_weight = sum(WEIGHTS[k] for k, value in c.items() if value is not None)
    coverage = available_weight
    complete = coverage == 100
    raw_points = sum(value for value in c.values() if value is not None)
    score = round(raw_points) if complete else None
    if not complete: classification = "INSUFFICIENT_DATA"
    elif score >= 85: classification = "STRONG_BUY_CANDIDATE"
    elif score >= 70: classification = "BUY_CANDIDATE"
    elif score >= 50: classification = "WATCHLIST"
    elif score >= 30: classification = "WEAK"
    else: classification = "AVOID"
    return {
        "score": score, "classification": classification, "score_coverage_pct": coverage,
        "components": c, "benchmark_return_63d_pct": benchmark_return_63d,
        "stock_return_63d_pct": v["return_63d_pct"] if math.isfinite(v["return_63d_pct"]) else None,
        "latest_close": v["Close"] if math.isfinite(v["Close"]) else None,
        "latest_rsi_14": v["rsi_14"] if math.isfinite(v["rsi_14"]) else None,
        "latest_atr_pct": v["atr_pct"] if math.isfinite(v["atr_pct"]) else None,
        "rules_version": "0.2.0-research",
        "warning": "Research screening candidate only; rules have not been validated for investment decisions."
    }
