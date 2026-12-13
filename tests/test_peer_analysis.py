from datetime import UTC

import pytest

from nse_equity_research.fundamental.peer_analysis import (
    apply_fundamental_filters,
    build_company_research_report,
    compare_companies,
)


def _records(count=6):
    rows = []
    for index in range(count):
        rows.append({
            "ticker": f"CO{index}.NS",
            "sector": "Technology",
            "industry": "IT Services",
            "metrics": {
                "revenue_cagr_3y": 0.05 + index * 0.02,
                "pat_cagr_3y": 0.04 + index * 0.025,
                "roe": 0.08 + index * 0.03,
                "operating_margin": 0.10 + index * 0.01,
                "net_margin": 0.07 + index * 0.01,
                "debt_to_equity": 0.8 - index * 0.05,
                "trailing_pe": 35 - index,
                "price_to_book": 8 - index * 0.3,
            },
        })
    return rows


def test_peer_group_prefers_industry_and_scores_leader():
    records = _records()
    results = compare_companies(records, minimum_peer_count=5)
    assert results[0]["peer_group"] == "industry:it services"
    assert results[-1]["peer_score"] > results[0]["peer_score"]
    assert results[-1]["classification"] in {"PEER_RELATIVE_LEADER", "ABOVE_PEER_MEDIAN"}


def test_insufficient_peer_group_does_not_rank():
    results = compare_companies(_records(4), minimum_peer_count=5)
    assert all(item["peer_score"] is None for item in results)
    assert all(item["classification"] == "INSUFFICIENT_PEER_DATA" for item in results)


def test_missing_metrics_reduce_coverage_and_withhold_score():
    records = _records()
    for row in records:
        row["metrics"] = {"roe": row["metrics"]["roe"]}
    results = compare_companies(records, minimum_peer_count=5)
    assert all(item["peer_score"] is None for item in results)
    assert all(item["classification"] == "INSUFFICIENT_METRIC_COVERAGE" for item in results)


def test_metric_missing_for_subject_is_not_imputed():
    records = _records()
    records[0]["metrics"]["roe"] = None
    result = compare_companies(records, minimum_peer_count=5)[0]
    assert "roe" not in result["metric_percentiles"]


def test_filters_are_configurable_and_missing_fails_closed():
    record = {"ticker": "X", "metrics": {"roe": 0.15, "debt_to_equity": None}}
    result = apply_fundamental_filters(record, {"roe": {"min": 0.1}, "debt_to_equity": {"max": 1}})
    assert result["filter_status"] == "NOT_EVALUABLE"
    assert not result["eligible_under_configured_filters"]


def test_failed_filter_is_not_eligible():
    result = apply_fundamental_filters({"metrics": {"roe": 0.05}}, {"roe": {"min": 0.1}})
    assert result["filter_status"] == "FAIL"
    assert not result["eligible_under_configured_filters"]


def test_report_preserves_missing_values():
    record = {"ticker": "X", "metrics": {"roe": None}}
    peer = {"ticker": "X", "peer_score": None, "classification": "INSUFFICIENT_METRIC_COVERAGE"}
    report = build_company_research_report(record, peer)
    assert report["metrics"]["roe"] is None
    assert report["peer_comparison"]["peer_score"] is None


def test_minimum_peer_count_validation():
    with pytest.raises(ValueError):
        compare_companies(_records(), minimum_peer_count=2)


def test_peer_rank_is_within_group_and_highest_score_ranks_first():
    results = compare_companies(_records(), minimum_peer_count=5)
    ranked = [item for item in results if item["peer_rank"] is not None]
    assert len(ranked) == 6
    assert min(item["peer_rank"] for item in ranked) == 1
    assert max(item["peer_rank"] for item in ranked) == 6


def test_non_positive_valuation_multiples_are_not_treated_as_cheap():
    records = _records()
    records[0]["metrics"]["trailing_pe"] = -5
    records[0]["metrics"]["price_to_book"] = 0
    result = compare_companies(records, minimum_peer_count=5)[0]
    assert "trailing_pe" not in result["metric_percentiles"]
    assert "price_to_book" not in result["metric_percentiles"]


def test_configurable_minimum_dimension_count_is_respected():
    records = _records()
    for row in records:
        row["metrics"] = {
            "revenue_cagr_3y": row["metrics"]["revenue_cagr_3y"],
            "roe": row["metrics"]["roe"],
        }
    default = compare_companies(records, minimum_peer_count=5, minimum_dimensions=3)
    relaxed = compare_companies(records, minimum_peer_count=5, minimum_dimensions=2)
    assert all(item["peer_score"] is None for item in default)
    assert all(item["peer_score"] is not None for item in relaxed)


def test_no_configured_filters_are_not_reported_as_eligible():
    result = apply_fundamental_filters({"metrics": {}})
    assert result["filter_status"] == "NO_FILTERS_CONFIGURED"
    assert result["eligible_under_configured_filters"] is None


def test_invalid_filter_bounds_are_rejected():
    with pytest.raises(ValueError):
        apply_fundamental_filters({"metrics": {"roe": 0.2}}, {"roe": {"min": 0.3, "max": 0.1}})


def _valuation_records(count=7):
    from datetime import datetime, timedelta
    now = datetime.now(UTC)
    rows = []
    for index in range(count):
        rows.append({
            "ticker": f"PEER{index}.NS", "sector": "Technology", "industry": "IT Services",
            "currency": "INR", "statement_basis": "consolidated",
            "retrieved_at_utc": (now - timedelta(days=index)).isoformat(),
            "valuation_basis": {"trailing_pe": "ttm", "price_to_book": "latest_balance_sheet"},
            "metrics": {"trailing_pe": 20 + index * 2, "price_to_book": 4 + index * .2},
        })
    return rows


def test_relative_valuation_requires_five_independent_peers_and_excludes_subject():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records(6)
    result = compare_peer_valuations(rows)[0]
    assert result["comparable_peer_count"] == 5
    assert rows[0]["ticker"] not in result["comparable_peer_tickers"]
    assert result["metric_comparisons"]["trailing_pe"]["status"] == "COMPARABLE"


def test_relative_valuation_small_sample_is_withheld():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    results = compare_peer_valuations(_valuation_records(5))
    assert all(row["metric_comparisons"]["trailing_pe"]["status"] == "INSUFFICIENT_PEER_SAMPLE" for row in results)


def test_relative_valuation_rejects_currency_and_statement_basis_mismatches():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records()
    rows[1]["currency"] = "USD"
    rows[2]["statement_basis"] = "standalone"
    result = compare_peer_valuations(rows)[0]
    assert result["rejected_peer_reasons"]["CURRENCY_UNKNOWN_OR_MISMATCH"] == 1
    assert result["rejected_peer_reasons"]["STATEMENT_BASIS_UNKNOWN_OR_MISMATCH"] == 1


def test_relative_valuation_requires_metric_basis_and_nonpositive_multiples_are_omitted():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records()
    rows[1]["valuation_basis"]["trailing_pe"] = "annual"
    rows[2]["metrics"]["trailing_pe"] = -2
    result = compare_peer_valuations(rows)[0]["metric_comparisons"]["trailing_pe"]
    assert result["peer_count"] == 4
    assert result["status"] == "INSUFFICIENT_PEER_SAMPLE"


def test_relative_valuation_flags_but_does_not_remove_outliers():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records(7)
    rows[-1]["metrics"]["trailing_pe"] = 200
    result = compare_peer_valuations(rows)[0]["metric_comparisons"]["trailing_pe"]
    assert result["peer_count"] == 6
    assert "PEER6.NS" in result["outlier_peer_tickers"]
    assert result["outliers_excluded"] is False


def test_relative_valuation_rejects_stale_and_missing_timestamps():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records()
    rows[1]["retrieved_at_utc"] = "2020-01-01T00:00:00+00:00"
    rows[2]["retrieved_at_utc"] = None
    result = compare_peer_valuations(rows)[0]
    assert result["rejected_peer_reasons"]["STALE_SNAPSHOT"] == 1
    assert result["rejected_peer_reasons"]["RETRIEVAL_TIMESTAMP_UNKNOWN"] == 1


def test_relative_valuation_requires_exact_industry_and_sector():
    from nse_equity_research.fundamental.peer_analysis import compare_peer_valuations
    rows = _valuation_records()
    rows[1]["industry"] = "Software Products"
    rows[2]["sector"] = "Financial Services"
    result = compare_peer_valuations(rows)[0]
    assert result["comparable_peer_count"] == 4
    assert result["metric_comparisons"]["trailing_pe"]["status"] == "INSUFFICIENT_PEER_SAMPLE"
