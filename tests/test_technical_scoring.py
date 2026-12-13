import pandas as pd

from nse_equity_research.technical.scoring import score_latest


def test_complete_score_is_bounded_and_classified():
    row = {"Close":120,"sma_50":110,"sma_200":100,"rsi_14":60,"macd":2,
           "macd_signal":1,"relative_volume_20":1.6,"prior_20d_high":118,
           "atr_pct":2.5,"return_63d_pct":12}
    result = score_latest(pd.DataFrame([row]), benchmark_return_63d=5)
    assert 0 <= result["score"] <= 100
    assert result["score_coverage_pct"] == 100
    assert result["classification"] in {"STRONG_BUY_CANDIDATE","BUY_CANDIDATE","WATCHLIST","WEAK","AVOID"}
    assert sum(result["components"].values()) == result["score"]


def test_missing_benchmark_does_not_turn_missing_data_into_zero_score():
    row = {"Close":120,"sma_50":110,"sma_200":100,"rsi_14":60,"macd":2,
           "macd_signal":1,"relative_volume_20":1.6,"prior_20d_high":118,
           "atr_pct":2.5,"return_63d_pct":12}
    result = score_latest(pd.DataFrame([row]), benchmark_return_63d=None)
    assert result["score"] is None
    assert result["classification"] == "INSUFFICIENT_DATA"
    assert result["components"]["relative_strength"] is None
    assert result["score_coverage_pct"] == 80
