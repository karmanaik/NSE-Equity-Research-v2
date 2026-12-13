import pandas as pd

from nse_equity_research.common.research_audit import audit_technical_frame
from nse_equity_research.technical.indicators import calculate_indicators
from nse_equity_research.technical.scoring import score_latest
from nse_equity_research.technical.strategies import calculate_risk_levels, detect_strategies


def analyse_security(ticker: str, prices: pd.DataFrame, benchmark_return_63d: float | None = None) -> tuple[pd.DataFrame, dict]:
    enriched = calculate_indicators(prices)
    result = score_latest(enriched, benchmark_return_63d=benchmark_return_63d)
    result["integrity_audit"] = audit_technical_frame(prices, enriched)
    result["ticker"] = ticker
    result["as_of"] = str(enriched.index[-1].date()) if not enriched.empty else None
    result["strategies"] = detect_strategies(enriched, benchmark_return_63d)
    result["risk_levels"] = calculate_risk_levels(enriched)
    result["active_strategy_count"] = sum(result["strategies"].values())
    return enriched, result
