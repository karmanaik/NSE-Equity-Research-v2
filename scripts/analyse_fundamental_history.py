"""Create descriptive historical fundamental reports from saved Yahoo snapshots."""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pandas as pd

from nse_equity_research.common.config import load_settings, resolve_project_path
from nse_equity_research.fundamental.history import (
    build_annual_fundamental_history,
    summarize_dividend_events,
    summarize_valuation_observations,
)
from nse_equity_research.fundamental.normalization import normalize_statement_rows


def _safe_ticker(ticker: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker)


def _json_safe(value):
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if pd.isna(value) if not isinstance(value, (str, bytes, bool, int, float, type(None))) else False:
        return None
    if isinstance(value, float) and (pd.isna(value) or value in (float("inf"), float("-inf"))):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def main() -> None:
    settings = load_settings()
    raw_dir = resolve_project_path("data/raw/fundamentals")
    market_dir = resolve_project_path("data/historical/market")
    reports_dir = resolve_project_path(settings["data"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    snapshots_by_ticker: dict[str, list[dict]] = {}
    errors = []
    paths = sorted(raw_dir.glob("*_fundamentals.json")) if raw_dir.exists() else []
    for path in paths:
        try:
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            ticker = str(snapshot.get("ticker", "")).upper()
            if ticker:
                snapshots_by_ticker.setdefault(ticker, []).append(snapshot)
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            errors.append({"file": path.name, "error": str(exc)[:500]})

    results = {}
    summary_rows = []
    for ticker, snapshots in sorted(snapshots_by_ticker.items()):
        snapshots.sort(key=lambda item: str(item.get("retrieved_at_utc", "")))
        latest = snapshots[-1]
        facts = normalize_statement_rows(latest)
        annual_history = build_annual_fundamental_history(facts)
        valuation_history = summarize_valuation_observations(snapshots)

        market_path = market_dir / f"{_safe_ticker(ticker)}.parquet"
        dividend_history = {"status": "NO_MARKET_HISTORY_FILE", "annual_observations": [],
                            "limitations": ["No per-ticker market Parquet file was found."]}
        if market_path.exists():
            try:
                market = pd.read_parquet(market_path)
                dividend_history = summarize_dividend_events(market)
            except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
                dividend_history = {"status": "READ_ERROR", "annual_observations": [],
                                    "error": str(exc)[:500]}

        results[ticker] = {
            "annual_fundamental_history": annual_history,
            "archived_valuation_observations": valuation_history,
            "dividend_event_history": dividend_history,
            "snapshots_used_for_valuation_observations": len(snapshots),
            "latest_snapshot_retrieved_at_utc": latest.get("retrieved_at_utc"),
        }

        basis_groups = annual_history.get("statement_basis_groups", {})
        for basis, group in basis_groups.items():
            trends = group.get("metric_trends", {})
            summary_rows.append({
                "ticker": ticker,
                "statement_basis": basis,
                "periods_available": group.get("periods_available"),
                "latest_period_end": group.get("latest_period_end"),
                "revenue_latest": trends.get("revenue", {}).get("latest"),
                "revenue_cagr": trends.get("revenue", {}).get("cagr"),
                "pat_latest": trends.get("pat", {}).get("latest"),
                "pat_cagr": trends.get("pat", {}).get("cagr"),
                "eps_latest": trends.get("eps", {}).get("latest"),
                "eps_cagr": trends.get("eps", {}).get("cagr"),
                "roe_latest_year_end_proxy": trends.get("roe_year_end_equity_proxy", {}).get("latest"),
                "roa_latest_year_end_proxy": trends.get("roa_year_end_assets_proxy", {}).get("latest"),
                "operating_margin_latest": trends.get("operating_margin", {}).get("latest"),
                "net_margin_latest": trends.get("net_margin", {}).get("latest"),
                "debt_to_equity_latest": trends.get("debt_to_equity", {}).get("latest"),
                "cfo_to_pat_latest": trends.get("cfo_to_pat", {}).get("latest"),
                "fcf_latest": trends.get("free_cash_flow", {}).get("latest"),
                "trailing_pe_observation_percentile": valuation_history.get("historical_percentiles", {}).get("trailing_pe"),
                "price_to_book_observation_percentile": valuation_history.get("historical_percentiles", {}).get("price_to_book"),
                "dividend_history_status": dividend_history.get("status"),
            })

    report = {
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "provider": "yfinance_archived_snapshots_and_market_parquet",
        "tickers_found": len(snapshots_by_ticker),
        "snapshot_files_found": len(paths),
        "tickers_analysed": len(results),
        "file_errors": errors,
        "results": results,
        "global_limitations": [
            "Annual history uses the latest archived snapshot's available statements; provider revisions may have overwritten prior values.",
            "Yahoo Finance publication/availability dates are not reliably supplied, so no point-in-time fundamental backtest is possible.",
            "ROE/ROA use year-end balance-sheet proxies rather than average balances.",
            "Archived P/E and P/B percentiles are based only on monthly archived provider snapshots and are not reconstructed historical valuation series.",
            "Dividend event sums are not split-normalized and do not represent complete capital-allocation history.",
            "No event observed does not prove that no dividend was paid.",
            "No governance, buyback or complete capital-allocation history is inferred from missing Yahoo fields.",
        ],
    }
    (reports_dir / "fundamental_history.json").write_text(
        json.dumps(_json_safe(report), indent=2, allow_nan=False), encoding="utf-8"
    )
    pd.DataFrame(summary_rows).to_csv(reports_dir / "fundamental_history_summary.csv", index=False)
    print(json.dumps({key: value for key, value in report.items() if key not in {"results", "global_limitations"}}, indent=2))


if __name__ == "__main__":
    main()
