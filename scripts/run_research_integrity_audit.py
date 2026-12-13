"""Run deterministic technical/fundamental integrity checks on synthetic fixtures."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from nse_equity_research.common.research_audit import audit_fundamental_frame, audit_technical_frame
from nse_equity_research.technical.indicators import calculate_indicators


def main() -> None:
    index = pd.date_range("2024-01-01", periods=280, freq="B")
    close = pd.Series(np.linspace(100, 150, len(index)), index=index)
    prices = pd.DataFrame({"Open": close * .999, "High": close * 1.01,
                           "Low": close * .99, "Close": close, "Volume": 100_000}, index=index)
    technical = audit_technical_frame(prices, calculate_indicators(prices))
    facts = pd.DataFrame([{
        "ticker": "SYNTHETIC.NS", "statement_type": "income_annual", "metric": "Total Revenue",
        "period_end": "2025-03-31", "value": 100.0, "period_basis": "annual",
        "availability_date": None, "currency": "INR",
    }])
    fundamental = audit_fundamental_frame(facts, {"revenue_latest": 100.0})
    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "fixture_type": "synthetic_only_no_yahoo_requests",
        "technical": technical,
        "fundamental": fundamental,
        "overall_status": "PASS" if technical["status"] == "PASS" and fundamental["status"] == "PASS" else "REVIEW",
    }
    output = Path("data/reports/research_integrity_audit.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
