import pandas as pd

from nse_equity_research.common.candidate_batch import build_candidate_batch_report


def test_candidate_batch_report_identifies_next_actions_without_promoting():
    candidates = pd.DataFrame([
        {"symbol": "ABC", "company_name": "ABC Ltd", "yahoo_ticker": "ABC.NS"},
        {"symbol": "XYZ", "company_name": "XYZ Ltd", "yahoo_ticker": "XYZ.NS"},
    ])
    registry = pd.DataFrame([
        {"yahoo_ticker": "ABC.NS", "last_verification_status": "yahoo_equity_verified",
         "prepromotion_history_status": "success", "prepromotion_history_rows": "500"},
    ])
    coverage = pd.DataFrame([
        {"yahoo_ticker": "ABC.NS", "coverage_status": "history_available_quality_checks_passed", "rows": 500},
    ])
    active = pd.DataFrame(columns=["yahoo_ticker"])
    report = build_candidate_batch_report(candidates, registry, coverage, active)
    abc = report.set_index("yahoo_ticker").loc["ABC.NS"]
    xyz = report.set_index("yahoo_ticker").loc["XYZ.NS"]
    assert "Complete manual review" in abc["next_action"]
    assert abc["active_status"] == "not_active"
    assert xyz["identity_status"] == "never_checked"
    assert "Run budgeted Yahoo candidate verification" == xyz["next_action"]
    assert report["scope_warning"].str.contains("not proof").all()


def test_active_candidate_is_not_recommended_for_promotion():
    candidates = pd.DataFrame([{"symbol": "ABC", "company_name": "ABC", "yahoo_ticker": "ABC.NS"}])
    active = pd.DataFrame([{"yahoo_ticker": "ABC.NS"}])
    report = build_candidate_batch_report(candidates, pd.DataFrame(), active_universe=active)
    assert report.iloc[0]["active_status"] == "approved_for_research"
    assert report.iloc[0]["next_action"].startswith("Already active")


def test_empty_candidates_returns_stable_schema():
    report = build_candidate_batch_report(pd.DataFrame(), pd.DataFrame())
    assert "next_action" in report.columns
    assert report.empty


def test_verification_plan_is_non_mutating_and_budget_eligible():
    from nse_equity_research.common.candidate_batch import build_candidate_verification_plan

    queue = pd.DataFrame([{
        "yahoo_ticker": "ABC.NS", "identity_verification_due": True,
        "previous_status": "never_checked",
    }])
    usage = {"runs_started": 1, "actual_minutes": 10, "reserved_minutes": 0}
    limits = {
        "max_runs_per_month": 6, "max_reserved_minutes_per_month": 90,
        "reserved_minutes_per_run": 15, "max_persistence_branch_mb": 250,
        "warning_percent": 80,
    }
    plan = build_candidate_verification_plan(queue, usage, limits, 1024 * 1024)
    assert plan["plan_status"] == "eligible_for_budgeted_execution"
    assert plan["network_requests_made"] == 0
    assert plan["budget_reservations_made"] == 0
    assert plan["promotions_made"] == 0
    assert plan["budget"]["projected_reserved_plus_actual_minutes"] == 25


def test_verification_plan_blocks_run_and_runtime_limits():
    from nse_equity_research.common.candidate_batch import build_candidate_verification_plan

    queue = pd.DataFrame([{"yahoo_ticker": "ABC.NS", "identity_verification_due": True}])
    usage = {"runs_started": 6, "actual_minutes": 80, "reserved_minutes": 0}
    limits = {
        "max_runs_per_month": 6, "max_reserved_minutes_per_month": 90,
        "reserved_minutes_per_run": 15, "max_persistence_branch_mb": 250,
        "warning_percent": 80,
    }
    plan = build_candidate_verification_plan(queue, usage, limits, 0)
    assert plan["plan_status"] == "blocked_or_no_work"
    assert any("run-count" in item for item in plan["blockers"])
    assert any("runtime" in item for item in plan["blockers"])


def test_verification_plan_reports_empty_queue():
    from nse_equity_research.common.candidate_batch import build_candidate_verification_plan

    limits = {
        "max_runs_per_month": 6, "max_reserved_minutes_per_month": 90,
        "reserved_minutes_per_run": 15, "max_persistence_branch_mb": 250,
        "warning_percent": 80,
    }
    plan = build_candidate_verification_plan(pd.DataFrame(), {}, limits, 0)
    assert plan["plan_status"] == "blocked_or_no_work"
    assert "No due candidates are queued" in plan["blockers"]


def test_candidate_batch_includes_historical_reliability_review():
    candidates = pd.DataFrame([{"symbol": "ABC", "company_name": "ABC", "yahoo_ticker": "ABC.NS"}])
    registry = pd.DataFrame([{
        "yahoo_ticker": "ABC.NS", "last_verification_status": "yahoo_equity_verified",
        "prepromotion_history_status": "success",
    }])
    coverage = pd.DataFrame([{
        "yahoo_ticker": "ABC.NS", "coverage_status": "history_available_quality_checks_passed",
    }])
    reliability = pd.DataFrame([{
        "ticker": "ABC.NS", "status": "REVIEW_REQUIRED", "quality_grade": "B",
        "potential_calendar_gaps": 1, "suspicious_moves": 1, "corporate_action_rows": 2,
    }])
    report = build_candidate_batch_report(
        candidates, registry, coverage, pd.DataFrame(), reliability
    )
    row = report.iloc[0]
    assert row["historical_reliability_status"] == "REVIEW_REQUIRED"
    assert row["potential_calendar_gaps"] == 1
    assert "Review historical freshness" in row["next_action"]
