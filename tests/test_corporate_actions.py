import pandas as pd

from nse_equity_research.common.corporate_actions import (
    extract_corporate_actions,
    separate_price_series,
)


def test_price_series_keeps_raw_and_adjusted_separate():
    frame = pd.DataFrame({
        "Open": [100.0, 101.0], "High": [102.0, 103.0],
        "Low": [99.0, 100.0], "Close": [101.0, 102.0],
        "Adj Close": [95.0, 96.0], "Volume": [1000, 1200],
    })
    result = separate_price_series(frame)
    assert result.loc[0, "close_raw"] == 101.0
    assert round(result.loc[0, "close_adjusted"], 6) == 95.0
    assert result.loc[0, "Close"] == 101.0


def test_extracts_dividend_and_split_events():
    frame = pd.DataFrame({
        "Dividends": [0.0, 2.5, 0.0],
        "Stock Splits": [0.0, 0.0, 2.0],
    }, index=pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]))
    events = extract_corporate_actions(frame, "TEST.NS")
    assert len(events) == 2
    assert set(events["action_type"]) == {"DIVIDEND", "SPLIT"}
