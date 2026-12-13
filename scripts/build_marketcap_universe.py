"""Bulk-fill the active universe with NSE stocks above a market cap, without manual review."""
from __future__ import annotations

import argparse
import shutil
import time
from datetime import UTC, datetime

import pandas as pd
import yfinance as yf

from nse_equity_research.common.config import resolve_project_path
from nse_equity_research.common.universe_promotion import ACTIVE_COLUMNS
from nse_equity_research.common.universe_registry import classify_sector_model, load_sector_mapping

CRORE = 10_000_000


def screen_nse(min_cap_inr: float) -> list[dict]:
    """Page through every NSE equity and filter market cap (INR) locally."""
    query = yf.EquityQuery("eq", ["exchange", "NSI"])
    found: dict[str, dict] = {}
    offset = 0
    while True:
        response = yf.screen(query, offset=offset, size=250, sortField="ticker", sortAsc=True)
        quotes = response.get("quotes") or []
        if not quotes:
            break
        for quote in quotes:
            ticker = str(quote.get("symbol", "")).upper()
            if ticker.endswith(".NS") and (quote.get("marketCap") or 0) >= min_cap_inr:
                found[ticker] = quote
        offset += len(quotes)
        print(f"Screened {offset} of {response.get('total', '?')}, kept {len(found)}")
        if offset >= (response.get("total") or float("inf")):
            break
        time.sleep(1)
    return [found[ticker] for ticker in sorted(found)]


def sector_of(ticker: str) -> tuple[str, str]:
    for attempt in range(3):
        try:
            info = yf.Ticker(ticker).info
            return info.get("sector") or "", info.get("industry") or ""
        except Exception as exc:  # noqa: BLE001 - one bad ticker must not stop the run
            print(f"{ticker}: {exc}")
            time.sleep(10 * (attempt + 1))
    return "", ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-cap-crore", type=float, default=5000)
    args = parser.parse_args()

    quotes = screen_nse(args.min_cap_crore * CRORE)
    if not quotes:
        raise SystemExit("No stocks returned; the active universe was not changed.")

    mapping_path = resolve_project_path("config/sector_mapping.yaml")
    mapping = load_sector_mapping(mapping_path)

    cache_path = resolve_project_path("data/processed/sector_cache.csv")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache: dict[str, tuple[str, str]] = {}
    if cache_path.exists():
        for row in pd.read_csv(cache_path, dtype=str).fillna("").itertuples():
            cache[row.ticker] = (row.sector, row.industry)

    now = datetime.now(UTC).isoformat()
    rows = []
    for number, quote in enumerate(quotes, 1):
        ticker = quote["symbol"].upper()
        sector, industry = cache.get(ticker, ("", ""))
        if not sector:
            sector, industry = sector_of(ticker)
            if sector:  # cache successes only, so failures are retried next run
                cache[ticker] = (sector, industry)
                pd.DataFrame(
                    [(t, s, i) for t, (s, i) in cache.items()],
                    columns=["ticker", "sector", "industry"],
                ).to_csv(cache_path, index=False)
            time.sleep(0.5)
        sector, industry = sector or "Unknown", industry or "Unknown"
        rows.append({
            "symbol": ticker.removesuffix(".NS"),
            "company_name": quote.get("longName") or quote.get("shortName") or ticker,
            "yahoo_ticker": ticker,
            "exchange": "NSE",
            "verification_status": "approved_for_research",
            "sector": sector,
            "industry": industry,
            "sector_model": classify_sector_model(sector, industry, mapping) or "general",
            "promoted_at_utc": now,
            "approved_by": "bulk_marketcap_import",
            "approval_notes": f"No manual review; market cap >= {args.min_cap_crore:g} crore",
        })
        if number % 50 == 0:
            print(f"Sector data: {number} of {len(quotes)}")

    active_path = resolve_project_path("config/universe_active.csv")
    if active_path.exists():
        shutil.copy2(active_path, active_path.with_suffix(".csv.bak"))
    pd.DataFrame(rows, columns=ACTIVE_COLUMNS).to_csv(active_path, index=False)
    unknown = sum(row["sector"] == "Unknown" for row in rows)
    print(f"Wrote {len(rows)} stocks to {active_path} ({unknown} with unknown sector)")


if __name__ == "__main__":
    main()
