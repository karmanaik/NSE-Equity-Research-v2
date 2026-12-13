"""Configurable Indian NSE cash-equity delivery transaction-cost model.

Rates are a research baseline, not a broker contract-note calculator. Keep
brokerage and DP charges configurable because they vary by broker/account.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

Side = Literal["BUY", "SELL"]


@dataclass(frozen=True)
class IndiaDeliveryCostModel:
    stt_rate: float = 0.001                 # 0.1% each side for delivery
    exchange_rate: float = 3.22 / 100_000  # NSE cash-market baseline, per side
    sebi_rate: float = 10 / 10_000_000     # ₹10 per crore, each side
    stamp_duty_rate: float = 0.00015       # 0.015%, buyer only
    gst_rate: float = 0.18                 # on brokerage + exchange + SEBI fees
    brokerage_per_order_inr: float = 20.0 # illustrative flat discount-broker assumption
    dp_charge_per_sell_order_inr: float = 0.0  # broker/depository-specific; excluded by default

    def __post_init__(self) -> None:
        for name in ("stt_rate", "exchange_rate", "sebi_rate", "stamp_duty_rate", "gst_rate",
                     "brokerage_per_order_inr", "dp_charge_per_sell_order_inr"):
            value = getattr(self, name)
            if value < 0:
                raise ValueError(f"{name} cannot be negative")

    def calculate(self, notional_inr: float, side: Side) -> dict[str, float | str]:
        if side not in ("BUY", "SELL"):
            raise ValueError("side must be BUY or SELL")
        if notional_inr < 0:
            raise ValueError("notional_inr cannot be negative")
        brokerage = self.brokerage_per_order_inr
        exchange = notional_inr * self.exchange_rate
        sebi = notional_inr * self.sebi_rate
        stt = notional_inr * self.stt_rate
        stamp = notional_inr * self.stamp_duty_rate if side == "BUY" else 0.0
        dp = self.dp_charge_per_sell_order_inr if side == "SELL" else 0.0
        gst = (brokerage + exchange + sebi + dp) * self.gst_rate
        components = {
            "side": side,
            "notional_inr": round(notional_inr, 4),
            "brokerage_inr": round(brokerage, 2),
            "stt_inr": round(stt, 2),
            "exchange_transaction_inr": round(exchange, 2),
            "sebi_turnover_inr": round(sebi, 2),
            "stamp_duty_inr": round(stamp, 2),
            "gst_inr": round(gst, 2),
            "dp_charge_inr": round(dp, 2),
        }
        components["total_cost_inr"] = round(sum(v for k, v in components.items()
                                                  if k.endswith("_inr") and k != "notional_inr"), 2)
        return components

    def metadata(self) -> dict:
        return asdict(self)
