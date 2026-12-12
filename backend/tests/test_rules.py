from app.main import RunRequest, build_run, run_blind_bug_benchmark, state


def test_clean_run_is_ready():
    for bug in state["bugs"].values():
        bug["enabled"] = False
    run = build_run(RunRequest(scenario_ids=["PAY-001", "PAY-007"]))
    assert run["verdict"] == "READY"
    assert all(item["status"] == "PASS" for item in run["results"])


def test_duplicate_order_bug_is_observed():
    for bug in state["bugs"].values():
        bug["enabled"] = False
    state["bugs"]["B04"]["enabled"] = True
    run = build_run(RunRequest(scenario_ids=["PAY-007"]))
    assert run["verdict"] == "NOT READY"
    assert run["findings"][0]["rule"] == "INT-09"
    state["bugs"]["B04"]["enabled"] = False


def test_blind_bug_benchmark_reports_measured_coverage():
    result = run_blind_bug_benchmark()
    assert result["measured"] is True
    assert result["detected"] == result["measurable_bugs"]
    assert result["measurable_bugs"] == 14
    assert {row["bug_id"] for row in result["coverage"] if row["status"] == "NOT_COVERED"} == set()
