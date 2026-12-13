"""Transparent daily-bar strategy flags and indicative risk levels."""
import math

import pandas as pd


def _f(row: pd.Series, key: str) -> float:
    try:
        x = float(row.get(key))
        return x if math.isfinite(x) else float("nan")
    except (TypeError, ValueError): return float("nan")


def detect_strategies(frame: pd.DataFrame, benchmark_return_63d: float | None = None) -> dict:
    if frame.empty: raise ValueError("Cannot evaluate strategies on empty data")
    r = frame.iloc[-1]
    x = {k: _f(r, k) for k in ["Close","Open","High","Low","sma_20","sma_50","sma_200","rsi_14","adx_14","relative_volume_20","prior_20d_high","prior_55d_high","prior_20d_low","atr_14","return_21d_pct","return_63d_pct","return_126d_pct","bb_width_pct","bb_width_percentile_126"]}
    def ok(*keys): return all(math.isfinite(x[k]) for k in keys)
    flags = {}
    flags["momentum_breakout"] = bool(ok("Close","prior_20d_high","sma_50","sma_200","rsi_14","adx_14","relative_volume_20") and x["Close"] > x["prior_20d_high"] and x["Close"] > x["sma_50"] > x["sma_200"] and 55 <= x["rsi_14"] <= 75 and x["adx_14"] > 20 and x["relative_volume_20"] >= 1.5)
    # Pullback proxy: within 3% of SMA20 or SMA50; requires a positive trend and non-expanding volume.
    near_average = ok("Close","sma_20","sma_50") and min(abs(x["Close"]/x["sma_20"]-1), abs(x["Close"]/x["sma_50"]-1)) <= .03
    flags["trend_continuation"] = bool(ok("Close","sma_20","sma_50","sma_200","relative_volume_20") and x["Close"] > x["sma_200"] and x["sma_20"] > x["sma_50"] and near_average and x["relative_volume_20"] <= 1.2)
    flags["volatility_contraction_breakout"] = bool(ok("Close","prior_20d_high","bb_width_percentile_126","relative_volume_20") and x["bb_width_percentile_126"] <= 20 and x["Close"] > x["prior_20d_high"] and x["relative_volume_20"] >= 1.5)
    flags["relative_strength_leader"] = bool(benchmark_return_63d is not None and ok("Close","sma_50","sma_200","return_63d_pct","return_126d_pct") and x["Close"] > x["sma_50"] > x["sma_200"] and x["return_63d_pct"] > benchmark_return_63d and x["return_126d_pct"] > 0)
    # Conservative reversal proxy: prior oversold condition followed by RSI recovery and positive candle.
    prior_rsi = _f(frame.iloc[-2], "rsi_14") if len(frame) > 1 else float("nan")
    flags["reversal_watch"] = bool(ok("Close","Open","prior_20d_low","rsi_14") and math.isfinite(prior_rsi) and prior_rsi < 35 and x["rsi_14"] > prior_rsi and x["Close"] > x["Open"] and x["Close"] >= x["prior_20d_low"])
    return flags


def calculate_risk_levels(frame: pd.DataFrame, atr_multiple: float = 2.0) -> dict:
    if frame.empty: raise ValueError("Cannot calculate risk levels on empty data")
    r = frame.iloc[-1]
    close, atr, swing = _f(r,"Close"), _f(r,"atr_14"), _f(r,"prior_20d_low")
    if not all(math.isfinite(z) for z in (close,atr,swing)) or close <= 0 or atr <= 0:
        return {"reference_close": close if math.isfinite(close) else None, "stop_loss_reference": None, "risk_per_share": None, "target_2r": None, "target_3r": None, "method": "unavailable_insufficient_data"}
    # Tighter of the two long-side invalidation references, while remaining below the close.
    candidates = [z for z in (close - atr_multiple*atr, swing) if 0 < z < close]
    if not candidates: return {"reference_close": close, "stop_loss_reference": None, "risk_per_share": None, "target_2r": None, "target_3r": None, "method": "unavailable_no_valid_stop"}
    stop = max(candidates); risk = close-stop
    return {"reference_close": close, "stop_loss_reference": round(stop,2), "risk_per_share": round(risk,2), "target_2r": round(close+2*risk,2), "target_3r": round(close+3*risk,2), "method": "higher_of_2x_ATR_stop_or_prior_20d_swing_low", "note": "Indicative levels from latest close; not an order or guaranteed execution price."}
