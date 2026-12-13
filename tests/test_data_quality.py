import pandas as pd

from nse_equity_research.common.data_quality import assess_fundamental_facts, assess_price_quality


def test_price_quality_flags_bad_ohlc():
    frame = pd.DataFrame({
        "Open": [10], "High": [9], "Low": [8], "Close": [9], "Volume": [100]
    }, index=pd.to_datetime(["2024-01-01"]))
    result = assess_price_quality(frame)
    assert "invalid_ohlc_relationship" in result["issues"]


def test_fundamental_quality_flags_missing_point_in_time_fields():
    frame = pd.DataFrame([{
        "ticker": "TEST.NS", "statement_type": "annual_income",
        "metric": "Total Revenue", "period_end": "2024-03-31", "value": 100.0,
        "availability_date": None, "currency": None,
    }])
    result = assess_fundamental_facts(frame)
    assert "publication_availability_date_unavailable" in result["issues"]
    assert "currency_unavailable" in result["issues"]
