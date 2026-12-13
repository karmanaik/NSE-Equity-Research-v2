from datetime import UTC, datetime

import pandas as pd
import pytest

from nse_equity_research.common.universe_ledger import reconcile_discovery_run
from nse_equity_research.technical.backtest import run_long_only_backtest
from nse_equity_research.technical.portfolio_simulation import run_shared_capital_backtest
from nse_equity_research.technical.strategies import detect_strategies

INDEX = pd.date_range("2026-01-01", periods=3)


def _prices(rows):
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "atr_14"], index=INDEX)


FLAT = [100, 101, 99, 100, 5]
SIGNAL = pd.Series([True, False, False], index=INDEX)


def test_stop_is_checked_on_the_entry_bar():
    prices = _prices([FLAT, [100, 101, 70, 99, 5], FLAT])
    single = run_long_only_backtest(prices, SIGNAL)
    shared = run_shared_capital_backtest(
        {"A.NS": {"prices": prices, "signals": SIGNAL}}, max_participation_rate=None
    )
    for result in (single, shared):
        assert [t["exit_reason"] for t in result["trades"]] == ["stop"]
        assert result["trades"][0]["holding_bars"] == 1


def test_sizing_ignores_the_same_day_close():
    def quantity(close_a):
        a = _prices([FLAT, FLAT, [100, 101, 99, close_a, 5]])
        b = _prices([FLAT, FLAT, FLAT])
        result = run_shared_capital_backtest(
            {
                "A.NS": {"prices": a, "signals": SIGNAL},
                "B.NS": {"prices": b, "signals": pd.Series([False, True, False], index=INDEX)},
            },
            risk_fraction=0.05,
            max_stock_exposure_fraction=0.2,
            max_sector_exposure_fraction=1.0,
            max_portfolio_open_risk_fraction=0.5,
            max_participation_rate=None,
        )
        return [p["quantity"] for p in result["open_positions"] if p["ticker"] == "B.NS"]

    assert quantity(100) == quantity(109)


def test_reversal_watch_needs_a_positive_candle():
    frame = pd.DataFrame(
        {"Close": [95, 96], "Open": [95, 110], "High": [96, 111], "Low": [94, 95],
         "rsi_14": [30, 33], "prior_20d_low": [90, 90]}
    )
    assert not detect_strategies(frame)["reversal_watch"]


def test_ledger_rejects_backfill_and_unsafe_run_id(tmp_path):
    source = tmp_path / "run.csv"
    pd.DataFrame({"yahoo_ticker": ["AAA.NS"]}).to_csv(source, index=False)
    ledger = tmp_path / "ledger"
    with pytest.raises(ValueError, match="unsupported characters"):
        reconcile_discovery_run(source, ledger, run_id="2026/12")
    assert not ledger.exists()
    reconcile_discovery_run(
        source, ledger, run_id="new", observed_at=datetime(2026, 2, 1, tzinfo=UTC)
    )
    with pytest.raises(ValueError, match="chronological"):
        reconcile_discovery_run(
            source, ledger, run_id="old", observed_at=datetime(2026, 1, 1, tzinfo=UTC)
        )
