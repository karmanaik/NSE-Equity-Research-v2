import numpy as np
import pandas as pd

from nse_equity_research.technical.strategies import calculate_risk_levels, detect_strategies


def test_strategy_flags_and_risk_levels_are_returned():
    n = 280
    dates = pd.bdate_range("2024-01-01", periods=n)
    close = np.linspace(100, 180, n)
    frame = pd.DataFrame({
        "Close": close, "High": close * 1.01, "Low": close * .99,
        "sma_20": close * .995, "sma_50": close * .98, "sma_200": close * .90,
        "rsi_14": 62, "adx_14": 25, "relative_volume_20": 1.7,
        "prior_20d_high": close[-1] - 1, "prior_55d_high": close[-1] - 2,
        "prior_20d_low": close[-1] - 5, "atr_14": 2.0,
        "return_21d_pct": 5, "return_63d_pct": 15, "return_126d_pct": 25,
        "bb_width_pct": 4, "bb_width_percentile_126": 10,
    }, index=dates)
    flags = detect_strategies(frame, benchmark_return_63d=5)
    assert flags["momentum_breakout"] is True
    assert flags["relative_strength_leader"] is True
    risk = calculate_risk_levels(frame)
    assert risk["stop_loss_reference"] < risk["reference_close"]
    assert risk["target_2r"] > risk["reference_close"]
    assert risk["target_3r"] > risk["target_2r"]


def test_risk_levels_fail_closed_when_atr_missing():
    frame = pd.DataFrame([{"Close":100,"atr_14":np.nan,"prior_20d_low":95}])
    result = calculate_risk_levels(frame)
    assert result["stop_loss_reference"] is None
