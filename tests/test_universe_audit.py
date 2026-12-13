import pandas as pd

from nse_equity_research.common.universe import (
    build_universe_audit,
    universe_coverage_summary,
    verify_yahoo_ticker,
)


class FakeTicker:
    def __init__(self, history=None, info=None, error=None):
        self._history = history if history is not None else pd.DataFrame({"Close": [100.0]})
        self._info = info if info is not None else {
            "quoteType": "EQUITY", "currency": "INR", "exchange": "NSI", "longName": "Example Ltd"
        }
        self._error = error

    def history(self, **kwargs):
        if self._error:
            raise RuntimeError(self._error)
        return self._history

    def get_info(self):
        return self._info


def test_verify_yahoo_equity_metadata_and_history():
    result = verify_yahoo_ticker("EXAMPLE.NS", ticker_factory=lambda _: FakeTicker())
    assert result["verification_status"] == "yahoo_equity_verified"
    assert result["currency"] == "INR"


def test_history_without_equity_metadata_is_not_verified():
    result = verify_yahoo_ticker(
        "EXAMPLE.NS",
        ticker_factory=lambda _: FakeTicker(info={"quoteType": "ETF", "currency": "INR", "exchange": "NSI"}),
    )
    assert result["verification_status"] == "history_only_or_metadata_inconclusive"


def test_no_history_is_unverified():
    result = verify_yahoo_ticker(
        "MISSING.NS",
        ticker_factory=lambda _: FakeTicker(history=pd.DataFrame()),
    )
    assert result["verification_status"] == "unverified"


def test_audit_summary_does_not_claim_exchange_completeness():
    candidates = pd.DataFrame([{"symbol": "ABC", "company_name": "ABC Ltd", "yahoo_ticker": "ABC.NS", "exchange": "NSE", "verification_status": "candidate", "notes": ""}])
    audit = build_universe_audit(candidates, verifier=lambda ticker: {
        "yahoo_ticker": ticker, "verification_status": "yahoo_equity_verified"
    })
    summary = universe_coverage_summary(audit)
    assert summary["candidate_count"] == 1
    assert summary["yahoo_equity_verified_count"] == 1
    assert summary["coverage_claim"] == "candidate_list_only_not_exchange_completeness"
