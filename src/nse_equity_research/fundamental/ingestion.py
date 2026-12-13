import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

STATEMENT_ATTRIBUTES = {
    "income_annual": "income_stmt",
    "balance_annual": "balance_sheet",
    "cashflow_annual": "cashflow",
    "income_quarterly": "quarterly_income_stmt",
    "balance_quarterly": "quarterly_balance_sheet",
    "cashflow_quarterly": "quarterly_cashflow",
}


def fetch_fundamental_snapshot(ticker_symbol: str) -> dict:
    import yfinance as yf
    ticker = yf.Ticker(ticker_symbol)
    snapshot = {
        "ticker": ticker_symbol,
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "provider": "yfinance",
        "statement_basis": "unknown",  # yfinance does not reliably label consolidated/standalone basis
        "info": {},
        "statements": {},
        "errors": {},
    }

    try:
        info = ticker.get_info()
        # Keep only selected descriptive/ratio fields; avoid storing the full opaque payload.
        allowed = [
            "longName", "shortName", "sector", "industry", "currency",
            "marketCap", "enterpriseValue", "trailingPE", "forwardPE", "priceToBook",
            "currentPrice", "regularMarketPrice", "previousClose", "ebitda",
            "returnOnEquity", "returnOnAssets", "profitMargins",
            "operatingMargins", "grossMargins", "debtToEquity",
            "currentRatio", "quickRatio", "dividendYield",
            "sharesOutstanding", "website",
        ]
        snapshot["info"] = {key: info.get(key) for key in allowed if key in info}
    except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
        snapshot["errors"]["info"] = str(exc)[:500]

    for key, attribute in STATEMENT_ATTRIBUTES.items():
        try:
            statement = getattr(ticker, attribute)
            if statement is None or statement.empty:
                snapshot["statements"][key] = []
            else:
                long_form = (
                    statement.rename_axis("metric")
                    .reset_index()
                    .melt(id_vars=["metric"], var_name="period_end", value_name="value")
                )
                long_form["ticker"] = ticker_symbol
                long_form["statement_type"] = key
                snapshot["statements"][key] = long_form.to_dict(orient="records")
        except Exception as exc:  # noqa: BLE001 - isolate and report unexpected provider/data failures.
            snapshot["errors"][key] = str(exc)[:500]
            snapshot["statements"][key] = []

    return snapshot


def _json_safe(value):
    """Convert pandas/numpy scalars and non-finite values to strict JSON values."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if pd.isna(value) if not isinstance(value, (str, bytes, bool, int, float)) else False:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def save_fundamental_snapshot(snapshot: dict, output_dir: str | Path) -> Path:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    safe_ticker = snapshot["ticker"].replace("/", "_").replace(".", "_")
    retrieved = str(snapshot.get("retrieved_at_utc", "unknown"))
    safe_timestamp = retrieved.replace(":", "").replace("-", "").replace("+", "_").replace(".", "_")
    path = output / f"{safe_ticker}_{safe_timestamp}_fundamentals.json"
    path.write_text(json.dumps(_json_safe(snapshot), indent=2, allow_nan=False), encoding="utf-8")
    return path
