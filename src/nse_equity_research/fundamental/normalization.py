"""Normalize yfinance statement snapshots without inventing missing values."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def normalize_statement_rows(snapshot: dict) -> pd.DataFrame:
    """Return long-form facts with explicit period, statement and retrieval metadata.

    yfinance does not reliably identify consolidated versus standalone statements or
    publication timestamps. Both are explicitly retained as unknown/null.
    """
    rows: list[dict] = []
    ticker = snapshot.get("ticker")
    retrieved_at = snapshot.get("retrieved_at_utc")
    info = snapshot.get("info") or {}
    for statement_type, facts in (snapshot.get("statements") or {}).items():
        for fact in facts or []:
            period = pd.to_datetime(fact.get("period_end"), errors="coerce")
            if pd.isna(period):
                continue
            rows.append({
                "ticker": ticker,
                "statement_type": statement_type,
                "metric": str(fact.get("metric", "")).strip(),
                "period_end": period.date().isoformat(),
                "value": _number(fact.get("value")),
                "currency": info.get("currency"),
                "retrieved_at_utc": retrieved_at,
                "provider": snapshot.get("provider", "yfinance"),
                "availability_date": fact.get("availability_date"),
                "statement_basis": fact.get("statement_basis", snapshot.get("statement_basis", "unknown")) or "unknown",
                "period_basis": "annual" if "annual" in statement_type else "quarterly",
                "unit": fact.get("unit"),
            })
    columns = ["ticker", "statement_type", "metric", "period_end", "value", "currency",
               "retrieved_at_utc", "provider", "availability_date", "statement_basis",
               "period_basis", "unit"]
    if not rows:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(rows, columns=columns)
    return frame.sort_values(["statement_type", "metric", "period_end"]).reset_index(drop=True)


def save_normalized_facts(frame: pd.DataFrame, path: str) -> None:
    """Write normalized facts as Parquet when available, otherwise CSV."""
    from pathlib import Path
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".parquet":
        frame.to_parquet(output, index=False)
    else:
        frame.to_csv(output, index=False)
