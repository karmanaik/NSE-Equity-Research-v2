"""Shared-cash, multi-equity long-only portfolio backtest.

Signals are formed at the prior close and filled at the next available open.
This is a research simulator, not an execution or broker-order system.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _validate_config(initial_capital: float, risk_fraction: float, max_positions: int,
                     max_stock_exposure_fraction: float, max_sector_exposure_fraction: float,
                     max_portfolio_open_risk_fraction: float, max_drawdown_halt_pct: float | None,
                     max_holding_bars: int, atr_multiple: float, target_r_multiple: float,
                     slippage_bps_per_side: float, max_participation_rate: float | None) -> None:
    if not _finite(initial_capital) or initial_capital <= 0:
        raise ValueError("initial_capital must be finite and positive")
    for name, value in (("risk_fraction", risk_fraction),
                        ("max_stock_exposure_fraction", max_stock_exposure_fraction),
                        ("max_sector_exposure_fraction", max_sector_exposure_fraction),
                        ("max_portfolio_open_risk_fraction", max_portfolio_open_risk_fraction)):
        if not _finite(value) or not 0 < value <= 1:
            raise ValueError(f"{name} must be within (0, 1]")
    if not isinstance(max_positions, int) or max_positions < 1:
        raise ValueError("max_positions must be a positive integer")
    if max_holding_bars < 1 or atr_multiple <= 0 or target_r_multiple <= 0:
        raise ValueError("holding period and ATR/target multiples must be positive")
    if slippage_bps_per_side < 0:
        raise ValueError("slippage_bps_per_side cannot be negative")
    if max_drawdown_halt_pct is not None and not 0 < max_drawdown_halt_pct < 100:
        raise ValueError("max_drawdown_halt_pct must be between 0 and 100")
    if max_participation_rate is not None and not 0 < max_participation_rate <= 1:
        raise ValueError("max_participation_rate must be within (0, 1]")


def run_shared_capital_backtest(
    instruments: dict[str, dict[str, Any]], *, initial_capital: float = 1_000_000.0,
    risk_fraction: float = 0.01, max_positions: int = 8,
    max_stock_exposure_fraction: float = 0.20,
    max_sector_exposure_fraction: float = 0.35,
    max_portfolio_open_risk_fraction: float = 0.05,
    max_drawdown_halt_pct: float | None = 20.0,
    atr_multiple: float = 2.0, target_r_multiple: float = 2.0,
    max_holding_bars: int = 20, slippage_bps_per_side: float = 5.0,
    max_participation_rate: float | None = 0.01,
    india_cost_model: IndiaDeliveryCostModel | None = None,
    benchmark: pd.Series | None = None,
) -> dict:
    """Simulate multiple NSE equities against one shared cash balance.

    Each instruments[ticker] has ``prices`` (OHLC, atr_14, optional Volume),
    ``signals`` (boolean indexed by signal date), optional ``sector`` and
    optional ``corporate_actions`` in the extractor's schema. Inputs are
    expected to use split-adjusted OHLC; split events are not applied again.
    Dividends are credited only for positions held at the previous close.
    """
    _validate_config(initial_capital, risk_fraction, max_positions,
                     max_stock_exposure_fraction, max_sector_exposure_fraction,
                     max_portfolio_open_risk_fraction, max_drawdown_halt_pct,
                     max_holding_bars, atr_multiple, target_r_multiple,
                     slippage_bps_per_side, max_participation_rate)
    if not instruments:
        raise ValueError("At least one instrument is required")

    prepared: dict[str, dict[str, Any]] = {}
    all_dates: set[pd.Timestamp] = set()
    for ticker, item in instruments.items():
        prices = pd.DataFrame(item.get("prices")).copy()
        if prices.empty:
            continue
        required = {"Open", "High", "Low", "Close", "atr_14"}
        missing = required - set(prices.columns)
        if missing:
            raise ValueError(f"{ticker}: missing price columns {sorted(missing)}")
        if prices.index.has_duplicates:
            raise ValueError(f"{ticker}: duplicate price dates")
        prices.index = pd.to_datetime(prices.index)
        prices = prices.sort_index()
        signals = pd.Series(item.get("signals", pd.Series(dtype=bool))).copy()
        if signals.index.has_duplicates:
            raise ValueError(f"{ticker}: duplicate signal dates")
        signals.index = pd.to_datetime(signals.index)
        signals = signals.reindex(prices.index).fillna(False).astype(bool)
        if max_participation_rate is not None and "Volume" not in prices:
            raise ValueError(f"{ticker}: Volume required for participation constraint")
        actions: dict[str, list[dict]] = defaultdict(list)
        action_frame = item.get("corporate_actions")
        if action_frame is not None and not pd.DataFrame(action_frame).empty:
            for action in pd.DataFrame(action_frame).to_dict("records"):
                if str(action.get("action_type", "")).upper() == "SPLIT":
                    # Prevent silently double-applying splits to split-adjusted bars.
                    continue
                if str(action.get("action_type", "")).upper() == "DIVIDEND":
                    actions[str(pd.Timestamp(action["ex_date"]).date())].append(action)
        prepared[ticker] = {"prices": prices, "signals": signals,
                            "sector": str(item.get("sector") or "unknown").strip().lower(),
                            "signal_strength": item.get("signal_strength"),
                            "actions": actions}
        all_dates.update(prices.index)
    if not prepared:
        raise ValueError("No non-empty price histories supplied")

    dates = pd.DatetimeIndex(sorted(all_dates))
    cash = float(initial_capital)
    positions: dict[str, dict[str, Any]] = {}
    trades: list[dict] = []
    curve: list[dict] = []
    peak_equity = float(initial_capital)
    halt_entries = False
    halt_date: str | None = None
    slip = slippage_bps_per_side / 10_000.0
    skipped = {"max_positions": 0, "insufficient_cash": 0, "stock_cap": 0,
               "sector_cap": 0, "portfolio_risk_cap": 0, "drawdown_halt": 0,
               "invalid_setup": 0, "participation_cap": 0}

    def bar_for(ticker: str, date: pd.Timestamp):
        frame = prepared[ticker]["prices"]
        return frame.loc[date] if date in frame.index else None

    def mark_equity(
        date: pd.Timestamp, field: str = "Close"
    ) -> tuple[float, float, dict[str, float]]:
        values: dict[str, float] = {}
        for ticker, pos in positions.items():
            bar = bar_for(ticker, date)
            mark = float(bar[field]) if bar is not None and _finite(bar[field]) else pos["last_mark"]
            values[ticker] = pos["quantity"] * mark
        return cash + sum(values.values()), sum(values.values()), values

    def close_position(ticker: str, date: pd.Timestamp, day_index: int,
                       exit_px: float, reason: str) -> None:
        nonlocal cash
        pos = positions[ticker]
        notional = pos["quantity"] * exit_px
        sell_cost = india_cost_model.calculate(notional, "SELL") if india_cost_model else {"total_cost_inr": 0.0}
        sell_fee = float(sell_cost["total_cost_inr"])
        proceeds = notional - sell_fee
        cash += proceeds
        gross_pnl = pos["quantity"] * (exit_px - pos["entry_price"])
        net_pnl = gross_pnl + pos["dividend_cash"] - pos["entry_fee"] - sell_fee
        trades.append({"ticker": ticker, "sector": pos["sector"],
            "signal_date": pos["signal_date"], "entry_date": pos["entry_date"],
            "exit_date": str(date.date()), "quantity": pos["quantity"],
            "entry_price": round(pos["entry_price"], 4), "exit_price": round(exit_px, 4),
            "stop_price": round(pos["stop"], 4), "target_price": round(pos["target"], 4),
            "exit_reason": reason, "holding_bars": day_index - pos["entry_day_index"] + 1,
            "gross_pnl_inr": round(gross_pnl, 2), "dividend_income_inr": round(pos["dividend_cash"], 2),
            "entry_fee_inr": round(pos["entry_fee"], 2), "exit_fee_inr": round(sell_fee, 2),
            "net_pnl_inr": round(net_pnl, 2),
            "net_return_on_entry_cost_pct": round(net_pnl / (pos["entry_notional"] + pos["entry_fee"]) * 100, 4),
            "initial_risk_inr": round(pos["initial_risk_inr"], 2),
            "net_r_multiple": round(net_pnl / pos["initial_risk_inr"], 4) if pos["initial_risk_inr"] else None})
        del positions[ticker]

    for day_index, date in enumerate(dates):
        exited_today: set[str] = set()
        entered_today: list[str] = []
        # Dividend entitlement: holding must exist before the ex-date session.
        for ticker, pos in list(positions.items()):
            for action in prepared[ticker]["actions"].get(str(date.date()), []):
                amount = float(action.get("cash_amount") or 0)
                if _finite(amount) and amount > 0:
                    dividend = pos["quantity"] * amount
                    cash += dividend
                    pos["dividend_cash"] += dividend

        # Exit management before considering new entries.
        for ticker in list(positions):
            bar = bar_for(ticker, date)
            if bar is None:
                continue
            pos = positions[ticker]
            o, h, l, c = (float(bar[k]) if _finite(bar[k]) else float("nan")
                          for k in ("Open", "High", "Low", "Close"))
            exit_px = None
            reason = None
            if _finite(o) and o <= pos["stop"]:
                exit_px, reason = o * (1 - slip), "gap_stop"
            elif _finite(l) and l <= pos["stop"]:
                exit_px, reason = pos["stop"] * (1 - slip), "stop"
            elif _finite(o) and o >= pos["target"]:
                exit_px, reason = o * (1 - slip), "gap_target"
            elif _finite(h) and h >= pos["target"]:
                exit_px, reason = pos["target"] * (1 - slip), "target"
            elif day_index - pos["entry_day_index"] + 1 >= max_holding_bars and _finite(c):
                exit_px, reason = c * (1 - slip), "time"
            if exit_px is not None:
                close_position(ticker, date, day_index, exit_px, reason)
                exited_today.add(ticker)

        equity, gross_exposure, market_values = mark_equity(date, "Open")
        peak_equity = max(peak_equity, equity)
        drawdown_pct = (equity / peak_equity - 1) * 100 if peak_equity else 0.0
        if max_drawdown_halt_pct is not None and drawdown_pct <= -max_drawdown_halt_pct:
            halt_entries = True
            halt_date = halt_date or str(date.date())

        # Candidates are sorted by descending optional signal_strength, then ticker.
        candidates = []
        for ticker, item in prepared.items():
            if ticker in positions or ticker in exited_today or date not in item["prices"].index:
                continue
            loc = item["prices"].index.get_loc(date)
            if loc == 0:
                continue
            prior_date = item["prices"].index[loc - 1]
            if prior_date not in item["signals"].index or not bool(item["signals"].loc[prior_date]):
                continue
            strength = item.get("signal_strength")
            if isinstance(strength, pd.Series):
                strength_value = strength.get(prior_date, 0.0)
            else:
                strength_value = 0.0
            candidates.append((-float(strength_value) if _finite(strength_value) else 0.0, ticker, prior_date))
        candidates.sort()

        for _, ticker, signal_date in candidates:
            if halt_entries:
                skipped["drawdown_halt"] += 1
                continue
            if len(positions) >= max_positions:
                skipped["max_positions"] += 1
                continue
            item = prepared[ticker]
            bar = bar_for(ticker, date)
            signal_bar = bar_for(ticker, signal_date)
            if bar is None or signal_bar is None or not _finite(bar["Open"]):
                skipped["invalid_setup"] += 1
                continue
            entry = float(bar["Open"]) * (1 + slip)
            signal_close = float(signal_bar["Close"]) if _finite(signal_bar["Close"]) else float("nan")
            signal_atr = float(signal_bar["atr_14"]) if _finite(signal_bar["atr_14"]) else float("nan")
            stop = signal_close - atr_multiple * signal_atr if _finite(signal_close) and _finite(signal_atr) else float("nan")
            risk_per_share = entry - stop
            if not _finite(risk_per_share) or risk_per_share <= 0 or entry <= 0:
                skipped["invalid_setup"] += 1
                continue
            equity, _, market_values = mark_equity(date, "Open")
            sector = item["sector"]
            sector_exposure = sum(value for held, value in market_values.items()
                                  if positions[held]["sector"] == sector)
            stock_cap_qty = math.floor(max(0.0, equity * max_stock_exposure_fraction) / entry)
            sector_room = max(0.0, equity * max_sector_exposure_fraction - sector_exposure)
            sector_cap_qty = math.floor(sector_room / entry)
            risk_used = sum(p["quantity"] * max(0.0, p["entry_price"] - p["stop"])
                            for p in positions.values())
            risk_room = max(0.0, equity * max_portfolio_open_risk_fraction - risk_used)
            risk_budget = min(equity * risk_fraction, risk_room)
            risk_qty = math.floor(risk_budget / risk_per_share)
            qty = min(stock_cap_qty, sector_cap_qty, risk_qty)
            if qty <= 0:
                if risk_qty <= 0: skipped["portfolio_risk_cap"] += 1
                elif sector_cap_qty <= 0: skipped["sector_cap"] += 1
                else: skipped["stock_cap"] += 1
                continue
            if max_participation_rate is not None:
                volume = float(signal_bar["Volume"]) if "Volume" in signal_bar.index and _finite(signal_bar["Volume"]) else 0.0
                capped = min(qty, math.floor(volume * max_participation_rate))
                if capped < qty:
                    skipped["participation_cap"] += 1
                qty = capped
            while qty > 0:
                notional = qty * entry
                buy_cost = india_cost_model.calculate(notional, "BUY") if india_cost_model else {"total_cost_inr": 0.0}
                entry_fee = float(buy_cost["total_cost_inr"])
                if notional + entry_fee <= cash + 1e-8:
                    break
                qty -= 1
            if qty <= 0:
                skipped["insufficient_cash"] += 1
                continue
            notional = qty * entry
            buy_cost = india_cost_model.calculate(notional, "BUY") if india_cost_model else {"total_cost_inr": 0.0}
            entry_fee = float(buy_cost["total_cost_inr"])
            cash -= notional + entry_fee
            positions[ticker] = {"quantity": qty, "entry_price": entry, "entry_notional": notional,
                "entry_fee": entry_fee, "entry_date": str(date.date()), "signal_date": str(signal_date.date()),
                "entry_day_index": day_index, "stop": stop, "target": entry + target_r_multiple * risk_per_share,
                "initial_risk_inr": qty * risk_per_share, "sector": sector, "dividend_cash": 0.0,
                "last_mark": entry}
            entered_today.append(ticker)

        # Entry-session stop/target checks run after all open entries, so intraday
        # proceeds cannot fund an order placed at that same open.
        for ticker in entered_today:
            bar, pos = bar_for(ticker, date), positions[ticker]
            if _finite(bar["Low"]) and float(bar["Low"]) <= pos["stop"]:
                close_position(ticker, date, day_index, pos["stop"] * (1 - slip), "stop")
            elif _finite(bar["High"]) and float(bar["High"]) >= pos["target"]:
                close_position(ticker, date, day_index, pos["target"] * (1 - slip), "target")

        equity, gross_exposure, market_values = mark_equity(date)
        peak_equity = max(peak_equity, equity)
        drawdown_pct = (equity / peak_equity - 1) * 100 if peak_equity else 0.0
        if max_drawdown_halt_pct is not None and drawdown_pct <= -max_drawdown_halt_pct:
            halt_entries = True
            halt_date = halt_date or str(date.date())
        for ticker, value in market_values.items():
            positions[ticker]["last_mark"] = value / positions[ticker]["quantity"]
        sector_values: dict[str, float] = defaultdict(float)
        for ticker, value in market_values.items():
            sector_values[positions[ticker]["sector"]] += value
        row = {"date": str(date.date()), "cash_inr": round(cash, 2),
               "portfolio_equity_inr": round(equity, 2), "gross_exposure_inr": round(gross_exposure, 2),
               "exposure_pct_of_equity": round(gross_exposure / equity * 100, 4) if equity else None,
               "open_positions": len(positions), "drawdown_pct": round(drawdown_pct, 4),
               "entries_halted": halt_entries}
        for sector, value in sorted(sector_values.items()):
            row[f"sector__{sector}__exposure_inr"] = round(value, 2)
        curve.append(row)

    curve_df = pd.DataFrame(curve)
    if curve_df.empty:
        raise ValueError("No common dated observations available")
    equity_series = curve_df.set_index(pd.to_datetime(curve_df["date"]))["portfolio_equity_inr"].astype(float)
    returns = equity_series.pct_change().dropna()
    std = returns.std(ddof=1) if len(returns) > 1 else np.nan
    sharpe = returns.mean() / std * math.sqrt(252) if _finite(std) and std > 0 else None
    peak = equity_series.cummax()
    drawdown = equity_series / peak - 1
    trades_df = pd.DataFrame(trades)
    pnl = trades_df["net_pnl_inr"] if not trades_df.empty else pd.Series(dtype=float)
    wins = pnl[pnl > 0].sum() if not pnl.empty else 0.0
    losses = abs(pnl[pnl < 0].sum()) if not pnl.empty else 0.0

    # Benchmark comparison: align benchmark returns to portfolio dates, never forward-fill its price.
    benchmark_metrics = None
    if benchmark is not None:
        bench = pd.Series(benchmark).copy()
        if bench.index.has_duplicates:
            raise ValueError("benchmark contains duplicate dates")
        bench.index = pd.to_datetime(bench.index)
        bench = pd.to_numeric(bench, errors="coerce").sort_index()
        aligned = bench.reindex(equity_series.index).dropna()
        if len(aligned) >= 2 and aligned.iloc[0] > 0:
            portfolio_window = equity_series.reindex(aligned.index).dropna()
            common = aligned.index.intersection(portfolio_window.index)
            if len(common) >= 2 and portfolio_window.loc[common[0]] > 0:
                benchmark_return = float(aligned.loc[common[-1]] / aligned.loc[common[0]] - 1) * 100
                portfolio_return = float(portfolio_window.loc[common[-1]] / portfolio_window.loc[common[0]] - 1) * 100
                benchmark_metrics = {
                    "benchmark_total_return_pct": round(benchmark_return, 4),
                    "portfolio_return_over_benchmark_window_pct": round(portfolio_return, 4),
                    "excess_return_over_benchmark_window_pct": round(portfolio_return - benchmark_return, 4),
                    "benchmark_observations": len(common),
                    "benchmark_start_date": str(common[0].date()),
                    "benchmark_end_date": str(common[-1].date())}

    # Pairwise correlation diagnostics on daily returns, using common valid observations.
    return_frame = pd.DataFrame({ticker: data["prices"]["Close"].reindex(dates).pct_change()
                                 for ticker, data in prepared.items()})
    corr = return_frame.corr(min_periods=20)
    corr_values = corr.where(~np.eye(len(corr), dtype=bool)).stack().dropna()
    correlation_metrics = {"pair_count": int(len(corr_values) // 2),
        "mean_pairwise_correlation": round(float(corr_values.mean()), 4) if len(corr_values) else None,
        "max_pairwise_correlation": round(float(corr_values.max()), 4) if len(corr_values) else None}
    open_positions = []
    for ticker, pos in positions.items():
        open_positions.append({"ticker": ticker, "sector": pos["sector"], "quantity": pos["quantity"],
            "entry_date": pos["entry_date"], "entry_price": round(pos["entry_price"], 4),
            "last_mark": round(pos["last_mark"], 4), "unrealised_pnl_before_exit_costs_inr": round(
                pos["quantity"] * (pos["last_mark"] - pos["entry_price"]) + pos["dividend_cash"] - pos["entry_fee"], 2)})
    metrics = {"initial_capital_inr": round(initial_capital, 2),
        "ending_equity_inr": round(float(equity_series.iloc[-1]), 2),
        "ending_cash_inr": round(cash, 2),
        "total_return_pct": round((float(equity_series.iloc[-1]) / initial_capital - 1) * 100, 4),
        "max_drawdown_pct": round(float(drawdown.min() * 100), 4),
        "sharpe_daily_annualised": round(float(sharpe), 4) if sharpe is not None else None,
        "closed_trade_count": len(trades),
        "win_rate_pct": round(float((pnl > 0).mean() * 100), 4) if len(pnl) else None,
        "profit_factor": round(float(wins / losses), 4) if losses > 0 else None,
        "net_closed_trade_pnl_inr": round(float(pnl.sum()), 2) if len(pnl) else 0.0,
        "peak_open_positions": int(curve_df["open_positions"].max()),
        "peak_gross_exposure_inr": round(float(curve_df["gross_exposure_inr"].max()), 2),
        "peak_exposure_pct_of_equity": round(float(curve_df["exposure_pct_of_equity"].max()), 4),
        "entries_halted": halt_entries, "entries_halted_first_date": halt_date,
        "open_positions_at_end": len(open_positions), "skipped_entries": skipped,
        **correlation_metrics}
    if benchmark_metrics:
        metrics.update(benchmark_metrics)
    return {"metrics": metrics, "trades": trades,
        "equity_curve": curve, "open_positions": open_positions,
        "correlation_matrix": corr.round(4).where(pd.notna(corr), None).to_dict(),
        "methodology": "Shared cash, long-only daily-bar portfolio. Prior-close signals enter at next available open; stop is assumed before target when both are touched. Entries are constrained by per-trade risk, aggregate open risk, stock exposure, sector exposure, max positions, available cash and optional signal-day volume participation. Split-adjusted OHLC is expected; dividends are credited from supplied ex-date actions. Open positions are marked to close and are not forcibly liquidated at the end. Benchmark uses aligned observations. Correlations are diagnostics, not a covariance-based optimizer."}
