from pathlib import Path

from nse_equity_research.common.universe import load_universe


def test_load_universe_seed():
    project_root = Path(__file__).resolve().parents[1]
    frame = load_universe(project_root / "config" / "universe_seed.csv")
    assert not frame.empty
    assert frame["yahoo_ticker"].str.endswith(".NS").all()
    assert frame["yahoo_ticker"].is_unique
