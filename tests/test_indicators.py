import numpy as np
import pandas as pd

from nse_equity_research.technical.indicators import calculate_indicators


def sample_prices(rows=280):
    dates = pd.bdate_range("2024-01-01", periods=rows)
    close = pd.Series(np.linspace(100, 180, rows) + np.sin(np.arange(rows) / 5), index=dates)
    return pd.DataFrame({
        "Open": close * 0.998,
        "High": close * 1.01,
        "Low": close * 0.99,
        "Close": close,
        "Volume": 100000 + (np.arange(rows) % 7) * 1000,
    }, index=dates)


def test_indicators_have_expected_columns_and_values():
    result = calculate_indicators(sample_prices())
    expected = {"sma_20", "sma_50", "sma_200", "rsi_14", "macd",
                "atr_14", "adx_14", "bb_width_pct", "relative_volume_20"}
    assert expected <= set(result.columns)
    assert np.isfinite(result["sma_200"].iloc[-1])
    assert 0 <= result["rsi_14"].iloc[-1] <= 100
