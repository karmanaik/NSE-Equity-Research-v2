"""Daily-bar, long-only event-driven backtest for research validation.

Signals are evaluated after a session closes and execute no earlier than the
next session's open. If a bar touches both stop and target, the stop is assumed
first (conservative OHLC-only convention).
"""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

from nse_equity_research.technical.india_costs import IndiaDeliveryCostModel


def breakout_entry_signals(indicators: pd.DataFrame) -> pd.Series:
    """Return a simple, reproducible 20-session breakout signal series.

    The signal on date t uses only date-t close and indicators calculated from
    data available through t. Execution is deferred to the next session.
    """
    required = {"Close", "prior_20d_high", "sma_50", "sma_200", "rsi_14", "atr_14"}
    missing = required - set(indicators.columns)
    if missing:
        raise ValueError(f"Missing columns for breakout signals: {sorted(missing)}")
    return (
        (indicators["Close"] > indicators["prior_20d_high"])
        & (indicators["Close"] > indicators["sma_50"])
        & (indicators["sma_50"] > indicators["sma_200"])
        & indicators["rsi_14"].between(50, 75)
        & indicators["atr_14"].gt(0)
    ).fillna(False).astype(bool)


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _metrics(trades: pd.DataFrame, equity_curve: pd.Series, initial_capital: float) -> dict:
    if trades.empty:
        return {
            "trade_count": 0, "win_rate_pct": None, "average_return_pct": None,
            "profit_factor": None, "expectancy_inr": None, "net_profit_inr": 0.0,
            "total_return_pct": 0.0, "max_drawdown_pct": 0.0, "average_holding_days": None,
            "sharpe_daily_annualised": None, "sortino_daily_annualised": None,
        }
    pnl = trades["net_pnl_inr"].astype(float)
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    gross_loss = abs(float(losses.sum()))
    returns = trades["net_return_pct"].astype(float)
    daily_returns = equity_curve.pct_change().replace([float("inf"), -float("inf")], pd.NA).dropna()
    std = daily_returns.std(ddof=1) if len(daily_returns) > 1 else float("nan")
    downside = daily_returns[daily_returns < 0]
    downside_std = downside.std(ddof=1) if len(downside) > 1 else float("nan")
    sharpe = (daily_returns.mean() / std * math.sqrt(252)) if _finite(std) and std > 0 else None
    sortino = (daily_returns.mean() / downside_std * math.sqrt(252)) if _finite(downside_std) and downside_std > 0 else None
    peak = equity_curve.cummax()
    drawdown = (equity_curve / peak - 1.0) * 100.0
    return {
        "trade_count": len(trades),
        "win_rate_pct": round(float((pnl > 0).mean() * 100), 4),
        "average_return_pct": round(float(returns.mean()), 4),
        "profit_factor": round(float(wins.sum() / gross_loss), 4) if gross_loss > 0 else None,
        "expectancy_inr": round(float(pnl.mean()), 2),
        "net_profit_inr": round(float(pnl.sum()), 2),
        "total_return_pct": round(float((equity_curve.iloc[-1] / initial_capital - 1) * 100), 4),
        "max_drawdown_pct": round(float(drawdown.min()), 4),
        "average_holding_days": round(float(trades["holding_bars"].mean()), 2),
        "sharpe_daily_annualised": round(float(sharpe), 4) if sharpe is not None else None,
        "sortino_daily_annualised": round(float(sortino), 4) if sortino is not None else None,
    }


def run_long_only_backtest(
    prices: pd.DataFrame,
    entry_signals: pd.Series,
    *,
    initial_capital: float = 100_000.0,
    risk_fraction: float = 0.01,
    max_capital_fraction: float = 0.95,
    atr_multiple: float = 2.0,
    target_r_multiple: float = 2.0,
    max_holding_bars: int = 20,
    fee_bps_per_side: float = 5.0,
    slippage_bps_per_side: float = 5.0,
    india_cost_model: IndiaDeliveryCostModel | None = None,
    corporate_actions: pd.DataFrame | None = None,
    price_basis: str = "split_adjusted",
    max_participation_rate: float | None = None,
) -> dict:
    """Run a single-position-at-a-time long-only backtest on daily OHLC bars.

    Risk-based quantity is capped by available capital. Fees and slippage are
    charged on both entry and exit notionals. Optional Indian delivery charges
    replace the legacy fee-bps proxy. Yahoo-style split-adjusted OHLC is the
    default; cash dividends are credited from ex-date events.
    """
    required = {"Open", "High", "Low", "Close", "atr_14"}
    missing = required - set(prices.columns)
    if missing:
        raise ValueError(f"Missing price columns: {sorted(missing)}")
    if initial_capital <= 0 or not 0 < risk_fraction <= 1 or not 0 < max_capital_fraction <= 1:
        raise ValueError("Capital and sizing fractions must be positive and within (0, 1].")
    if atr_multiple <= 0 or target_r_multiple <= 0 or max_holding_bars < 1:
        raise ValueError("ATR multiple, target R, and holding period must be positive.")
    if fee_bps_per_side < 0 or slippage_bps_per_side < 0:
        raise ValueError("Fees and slippage cannot be negative.")
    if price_basis not in {"split_adjusted", "unadjusted", "total_return_adjusted"}:
        raise ValueError("price_basis must be split_adjusted, unadjusted, or total_return_adjusted")
    if max_participation_rate is not None and not 0 < max_participation_rate <= 1:
        raise ValueError("max_participation_rate must be within (0, 1]")
    if max_participation_rate is not None and "Volume" not in prices.columns:
        raise ValueError("Volume is required when max_participation_rate is configured")
    if corporate_actions is not None:
        required_actions = {"ex_date", "action_type"}
        if not required_actions.issubset(corporate_actions.columns):
            raise ValueError(f"corporate_actions requires {sorted(required_actions)}")


    if prices.index.has_duplicates:
        raise ValueError("Price index contains duplicate timestamps; deduplicate before backtesting.")
    if entry_signals.index.has_duplicates:
        raise ValueError("Signal index contains duplicate timestamps; deduplicate before backtesting.")
    frame = prices.copy().sort_index()
    signals = entry_signals.reindex(frame.index).fillna(False).astype(bool)
    if frame.empty:
        return {"trades": [], "equity_curve": [], "initial_capital_inr": initial_capital,
                "metrics": _metrics(pd.DataFrame(), pd.Series([initial_capital]), initial_capital),
                "assumptions": _assumptions(locals())}

    slip = slippage_bps_per_side / 10_000.0
    fee = 0.0 if india_cost_model is not None else fee_bps_per_side / 10_000.0
    action_map: dict[str, list[dict]] = {}
    if corporate_actions is not None:
        for action in corporate_actions.to_dict("records"):
            action_map.setdefault(str(pd.Timestamp(action["ex_date"]).date()), []).append(action)
    equity = float(initial_capital)
    curve: list[dict] = []
    trades: list[dict] = []
    position = None

    def close_position(i: int, date: Any, exit_price: float, exit_reason: str) -> None:
        nonlocal equity, position
        exit_notional = position["quantity"] * exit_price
        exit_cost = (india_cost_model.calculate(exit_notional, "SELL")
                     if india_cost_model is not None else {"total_cost_inr": exit_notional * fee})
        exit_fee = float(exit_cost["total_cost_inr"])
        gross_pnl = position["quantity"] * (exit_price - position["entry_price"])
        net_pnl = gross_pnl + position["dividend_cash"] - position["entry_fee"] - exit_fee
        equity += gross_pnl - position["entry_fee"] - exit_fee
        trades.append({
            "signal_date": str(position["signal_date"]),
            "entry_date": str(position["entry_date"]), "exit_date": str(date),
            "entry_price": round(position["entry_price"], 4), "exit_price": round(exit_price, 4),
            "stop_price": round(position["stop"], 4), "target_price": round(position["target"], 4),
            "quantity": position["quantity"], "exit_reason": exit_reason,
            "holding_bars": i - position["entry_index"] + 1,
            "gross_pnl_inr": round(gross_pnl, 2),
            "fees_inr": round(position["entry_fee"] + exit_fee, 2),
            "dividend_income_inr": round(position["dividend_cash"], 2),
            "entry_cost_breakdown": position["entry_cost_breakdown"],
            "exit_cost_breakdown": exit_cost,
            "net_pnl_inr": round(net_pnl, 2),
            "net_return_pct": round(net_pnl / position["entry_notional"] * 100, 4),
            "initial_risk_inr": round(position["initial_risk_inr"], 2),
            "net_r_multiple": round(net_pnl / position["initial_risk_inr"], 4) if position["initial_risk_inr"] > 0 else None,
            "equity_after_trade": round(equity, 2),
        })
        position = None

    for i, (date, bar) in enumerate(frame.iterrows()):
        exited_today = False
        open_px, high, low, close = (float(bar[k]) if _finite(bar[k]) else float("nan") for k in ("Open", "High", "Low", "Close"))
        if position is not None:
            # Apply actions before evaluating ex-date OHLC. Yahoo OHLC is normally
            # split-adjusted; only explicitly unadjusted inputs alter share count.
            for action in action_map.get(str(pd.Timestamp(date).date()), []):
                action_type = str(action.get("action_type", "")).upper()
                if action_type == "SPLIT" and price_basis == "unadjusted":
                    ratio = float(action.get("split_ratio") or 0)
                    if not _finite(ratio) or ratio <= 0:
                        raise ValueError("Split action requires a positive split_ratio")
                    position["quantity"] = round(position["quantity"] * ratio)
                    position["entry_price"] /= ratio
                    position["stop"] /= ratio
                    position["target"] /= ratio
                elif action_type == "DIVIDEND" and price_basis != "total_return_adjusted":
                    dividend = float(action.get("cash_amount") or 0)
                    if _finite(dividend) and dividend > 0:
                        cash = position["quantity"] * dividend
                        position["dividend_cash"] += cash
                        equity += cash
            exit_price, exit_reason = None, None
            # Gap-through stop is filled at the open, with adverse slippage.
            if _finite(open_px) and open_px <= position["stop"]:
                exit_price, exit_reason = open_px * (1 - slip), "gap_stop"
            # A favorable gap through target is conservatively credited at target.
            elif _finite(open_px) and open_px >= position["target"]:
                exit_price, exit_reason = position["target"] * (1 - slip), "gap_target"
            elif _finite(low) and _finite(high):
                stop_hit = low <= position["stop"]
                target_hit = high >= position["target"]
                if stop_hit:  # If both hit in one daily bar, assume adverse ordering.
                    exit_price, exit_reason = position["stop"] * (1 - slip), "stop"
                elif target_hit:
                    exit_price, exit_reason = position["target"] * (1 - slip), "target"
            if (
                exit_price is None
                and i - position["entry_index"] >= max_holding_bars
                and _finite(close)
            ):
                exit_price, exit_reason = close * (1 - slip), "time_exit"
            if exit_price is not None:
                close_position(i, date, exit_price, exit_reason)
                exited_today = True

        # A signal generated at today's close may only enter on a later bar.
        if position is None and not exited_today and i > 0 and bool(signals.iloc[i - 1]) and _finite(open_px):
            signal_bar = frame.iloc[i - 1]
            signal_close = float(signal_bar["Close"]) if _finite(signal_bar["Close"]) else float("nan")
            signal_atr = float(signal_bar["atr_14"]) if _finite(signal_bar["atr_14"]) else float("nan")
            entry_price = open_px * (1 + slip)
            stop = signal_close - atr_multiple * signal_atr if _finite(signal_close) and _finite(signal_atr) else float("nan")
            risk_per_share = entry_price - stop
            if _finite(risk_per_share) and risk_per_share > 0 and entry_price > 0:
                risk_budget = equity * risk_fraction
                quantity_by_risk = math.floor(risk_budget / risk_per_share)
                capital_limit = equity * max_capital_fraction
                quantity_by_capital = math.floor(capital_limit / entry_price)
                quantity = max(0, min(quantity_by_risk, quantity_by_capital))
                if max_participation_rate is not None:
                    # Use signal-session volume, which is known before the next
                    # session open; entry-session full-day volume would leak future data.
                    signal_volume = (float(signal_bar["Volume"])
                                     if "Volume" in signal_bar.index and _finite(signal_bar["Volume"])
                                     else 0.0)
                    quantity = min(quantity, math.floor(signal_volume * max_participation_rate))
                # Recheck the full order-level charge (including fixed brokerage)
                # against the capital cap rather than estimating a per-share fee.
                while quantity > 0:
                    proposed_notional = quantity * entry_price
                    proposed_cost = (india_cost_model.calculate(proposed_notional, "BUY")["total_cost_inr"]
                                     if india_cost_model is not None else proposed_notional * fee)
                    if proposed_notional + proposed_cost <= capital_limit:
                        break
                    quantity -= 1
                if quantity > 0:
                    entry_notional = quantity * entry_price
                    entry_cost = (india_cost_model.calculate(entry_notional, "BUY")
                                  if india_cost_model is not None else {"total_cost_inr": entry_notional * fee})
                    entry_fee = float(entry_cost["total_cost_inr"])
                    position = {
                        "signal_date": frame.index[i - 1], "entry_date": date,
                        "entry_index": i, "entry_price": entry_price,
                        "stop": stop, "target": entry_price + target_r_multiple * risk_per_share,
                        "quantity": quantity, "entry_notional": entry_notional,
                        "entry_fee": entry_fee, "entry_cost_breakdown": entry_cost,
                        "dividend_cash": 0.0, "initial_risk_inr": risk_per_share * quantity,
                    }
                    # The entry session can itself reach the stop or target.
                    # Stop first, as for any other daily bar.
                    if _finite(low) and low <= position["stop"]:
                        close_position(i, date, position["stop"] * (1 - slip), "stop")
                    elif _finite(high) and high >= position["target"]:
                        close_position(i, date, position["target"] * (1 - slip), "target")
        marked_equity = equity
        if position is not None and _finite(close):
            marked_equity += position["quantity"] * (close - position["entry_price"]) - position["entry_fee"]
        gross_exposure = (position["quantity"] * close
                          if position is not None and _finite(close) else 0.0)
        curve.append({"date": str(date), "equity": round(marked_equity, 2),
                      "gross_exposure_inr": round(gross_exposure, 2)})

    # Close any remaining open position at the final close; no open position is carried silently.
    if position is not None:
        final_date, final_bar = frame.index[-1], frame.iloc[-1]
        final_close = float(final_bar["Close"])
        exit_price = final_close * (1 - slip)
        exit_notional = position["quantity"] * exit_price
        exit_cost = (india_cost_model.calculate(exit_notional, "SELL")
                     if india_cost_model is not None else {"total_cost_inr": exit_notional * fee})
        exit_fee = float(exit_cost["total_cost_inr"])
        gross_pnl = position["quantity"] * (exit_price - position["entry_price"])
        net_pnl = gross_pnl + position["dividend_cash"] - position["entry_fee"] - exit_fee
        equity += gross_pnl - position["entry_fee"] - exit_fee
        trades.append({
            "signal_date": str(position["signal_date"]), "entry_date": str(position["entry_date"]),
            "exit_date": str(final_date), "entry_price": round(position["entry_price"], 4),
            "exit_price": round(exit_price, 4), "stop_price": round(position["stop"], 4),
            "target_price": round(position["target"], 4), "quantity": position["quantity"],
            "exit_reason": "end_of_data", "holding_bars": len(frame) - position["entry_index"],
            "gross_pnl_inr": round(gross_pnl, 2), "fees_inr": round(position["entry_fee"] + exit_fee, 2),
            "dividend_income_inr": round(position["dividend_cash"], 2),
            "entry_cost_breakdown": position["entry_cost_breakdown"],
            "exit_cost_breakdown": exit_cost,
            "net_pnl_inr": round(net_pnl, 2),
            "net_return_pct": round(net_pnl / position["entry_notional"] * 100, 4),
            "initial_risk_inr": round(position["initial_risk_inr"], 2),
            "net_r_multiple": round(net_pnl / position["initial_risk_inr"], 4) if position["initial_risk_inr"] > 0 else None,
            "equity_after_trade": round(equity, 2),
        })
        if curve:
            curve[-1]["equity"] = round(equity, 2)
            curve[-1]["gross_exposure_inr"] = 0.0

    trade_frame = pd.DataFrame(trades)
    equity_frame = pd.DataFrame(curve)
    equity_series = pd.Series(equity_frame["equity"].astype(float).values) if not equity_frame.empty else pd.Series([initial_capital])
    return {
        "trades": trades,
        "equity_curve": curve,
        "initial_capital_inr": float(initial_capital),
        "metrics": _metrics(trade_frame, equity_series, initial_capital),
        "assumptions": {
            "execution": "signal at close; entry next session open",
            "same_bar_stop_and_target": "stop assumed first",
            "gap_stop": "filled at session open with adverse slippage",
            "gap_target": "filled at target with adverse slippage",
            "position_sizing": "risk-budget quantity capped by capital allocation and optional entry-volume participation",
            "dividends": "cash dividends credited on ex-date unless total_return_adjusted prices are supplied",
            "price_basis": price_basis,
            "corporate_actions": "split ratios change share count only for unadjusted OHLC; split_adjusted Yahoo OHLC must not be split-adjusted again",
            "costs": ({"model": "India cash delivery", **india_cost_model.metadata(),
                       "slippage_bps_per_side": slippage_bps_per_side}
                      if india_cost_model is not None else
                      {"model": "legacy fee proxy", "fee_bps_per_side": fee_bps_per_side,
                       "slippage_bps_per_side": slippage_bps_per_side}),
            "liquidity": {"max_participation_rate": max_participation_rate,
                          "note": "Entry quantity capped by same-day reported volume; does not model order-book depth or market impact."},
            "limitations": "Daily OHLC cannot reveal intraday sequence; participation cap is not an impact model; simplified charges exclude capital-gains tax and broker-specific fees unless configured.",
        },
    }


def _assumptions(_context: dict) -> dict:
    return {"execution": "signal at close; entry next session open", "limitations": "No trades generated."}
